#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kuwait Insurance Solvency Margin Calculator  (single-file PyQt6 application)
===========================================================================
Run:    python solvency_calculator.py
Tests:  pytest solvency_calculator.py          (engine tests are included at the bottom)

Methodology
-----------
* The Excel template "Kuwait Solvency Temp" is the primary reference for input
  structure, formulas, sign conventions and the DEFAULT coefficients.
* Articles 141-144 of the Executive Regulations are held as a SEPARATE, selectable
  coefficient set.  Differences between the two are highlighted, never silently
  replaced.  A template-based calculation is never labelled "compliant".
* Investment risk, S1 and BCAR are user inputs (no factors are invented here).

Sections of this file
---------------------
 1. Constants and reference data     5. Excel import
 2. Data model                       6. Reports (model, Excel, Word, PDF, charts)
 3. Calculation engine               7. PyQt6 interface
 4. SQLite database                  8. Application entry point + pytest tests
"""
from __future__ import annotations

import calendar
import copy
import csv
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import sqlite3
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

# ---- Start-up safety net ---------------------------------------------------------------
# If anything fails on start-up (for example a missing library) the reason is shown in a
# message box and saved to solvency_error.log, instead of the window closing silently.
def _popup(title: str, text: str) -> None:
    try:
        import tkinter
        from tkinter import messagebox
        r = tkinter.Tk()
        r.withdraw()
        messagebox.showerror(title, text)
        r.destroy()
    except Exception:
        print(title + "\n" + text)
        try:
            input("Press Enter to close...")
        except Exception:
            pass


def _log_error(text: str) -> None:
    try:
        (Path(__file__).resolve().parent / "solvency_error.log").write_text(text, encoding="utf-8")
    except Exception:
        pass


_MISSING = {"PyQt6": "PyQt6", "pandas": "pandas", "openpyxl": "openpyxl", "docx": "python-docx",
            "reportlab": "reportlab", "matplotlib": "matplotlib"}
if __name__ == "__main__":
    import importlib.util as _iu
    _gone = [pkg for mod, pkg in _MISSING.items() if _iu.find_spec(mod) is None]
    if _gone:
        _m = ("Missing libraries: " + ", ".join(_gone) + "\n\nOpen Command Prompt and run:\n"
              "pip install " + " ".join(_gone) + "\n\nPython used: " + sys.executable)
        _log_error(_m)
        _popup("Kuwait Solvency Calculator", _m)
        sys.exit(1)
# -----------------------------------------------------------------------------------------

import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter
from PyQt6.QtCore import QDate, QObject, QPropertyAnimation, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QKeySequence
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDateEdit, QDoubleSpinBox,
    QFileDialog, QFormLayout, QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect,
    QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPushButton, QScrollArea,
    QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout,
    QWidget,
)

APP_NAME = "Kuwait Insurance Solvency Margin Calculator"
APP_VERSION = "1.0.0"

# =====================================================================================
# 1. CONSTANTS AND REFERENCE DATA
# =====================================================================================
RI_CAP = 0.50                      # Art. 141: reinsurance deduction may not exceed 50 %
N_ROWS = 10                        # 9 template lines + 1 spare row (template row 15)
TOL = 0.0005                       # reconciliation tolerance (half a fils)

LOBS = ["ENGINEERING", "ENGINEERING RIA", "FIRE", "FIRE RIA", "MARINE", "MARINE RIA",
        "MISCELLANEOUS", "MOTOR COMPREHENSIVE", "MOTOR TPL"]

SET_TEMPLATE, SET_ART141, SET_CUSTOM = "TEMPLATE", "ARTICLE_141", "CUSTOM"
SET_LABELS = {
    SET_TEMPLATE: "Excel template coefficients (default)",
    SET_ART141: "Article 141 regulatory coefficients",
    SET_CUSTOM: "Custom (user-configured) coefficients",
}
# Template, Solvency sheet F5:F14 (premium) and F53:F62 (claims); spare row has none.
TEMPLATE_PREMIUM = [0.30, 0.30, 0.16, 0.30, 0.30, 0.30, 0.16, 0.20, 0.20, 0.0]
TEMPLATE_CLAIMS = [0.30, 0.30, 0.25, 0.30, 0.30, 0.30, 0.25, 0.25, 0.30, 0.0]
# Article 141 (scanned PDF p.51) mapped to the template's lines.
ART141_PREMIUM = [0.30, 0.30, 0.16, 0.30, 0.30, 0.30, 0.16, 0.20, 0.20, 0.0]
ART141_CLAIMS = [0.30, 0.30, 0.25, 0.30, 0.30, 0.30, 0.30, 0.25, 0.25, 0.0]

# (premium-method category, claims-method category, note)  -- one entry per line
BASIS = [
    ("Engineering insurance - 30%", "Engineering insurance - 30%", ""),
    ("Accepted reinsurance (all branches) - 30%",
     "Accepted reinsurance (all branches) - 30%", ""),
    ("Fire insurance - 16%", "Fire insurance - 25%", ""),
    ("Accepted reinsurance (all branches) - 30%",
     "Accepted reinsurance - 30% (direct Fire = 25%)",
     "RIA line treated as accepted reinsurance (30%). If the Unit treats inward fire "
     "business as Fire, the claims coefficient would be 25%."),
    ("Marine insurance - 30%", "Marine insurance - 30%", ""),
    ("Accepted reinsurance (all branches) - 30%",
     "Accepted reinsurance (all branches) - 30%", ""),
    ("Other non-life classes - 16%", "Other non-life classes - 30% (health = 25%)",
     "If MISCELLANEOUS includes health business, the claims coefficient for that "
     "portion is 25%; for other classes Article 141 gives 30%. Confirm the class mix."),
    ("Vehicle insurance - 20%", "Vehicle insurance - 25%", ""),
    ("Vehicle insurance - 20%", "Vehicle insurance - 25% (liability = 35%)",
     "Motor TPL is vehicle insurance by class but liability in nature. Article 141 gives "
     "25% (vehicle) or 35% (liability); the template uses 30%, which matches neither. "
     "Classification must be confirmed with the Unit."),
    ("Spare line - set manually", "Spare line - set manually",
     "Spare row: assign coefficients in the Custom set."),
]
NEEDS_CONFIRMATION = {3: "claims", 6: "claims", 8: "claims"}   # interpretation items

# The template coefficients are the accepted basis.  Set this to True to bring back the
# Template-vs-Article-141 discrepancy flags, banners and the comparison section in reports.
SHOW_DISCREPANCIES = False

# S1 (minimum capital requirement) does not apply to a foreign branch, so it is left out of
# the calculation, the screens, the reports and the validation.  Set True to bring it back.
USE_S1 = False

TEMPLATE_NOTES = [
    "Solvency sheet headers cite 'Article (41)'; they are read as Article 141.",
    "Solvency sheet rows 77-82 label the first asset 'Bank and cash balances (A1)' but link "
    "to 'Insurance contract assets' on the Equity and A&L sheet - labels are shifted. "
    "Totals are unaffected; this application uses the Equity and A&L sheet order.",
    "IFRS 17 sheet: 'Discounting' is labelled '-' but the template formula ADDS the row, so "
    "it must be entered as a negative number. The same convention is applied here.",
    "IFRS 17 check: (Net insurance liabilities + Net reinsurance) must equal "
    "L1 + L2 - A1 - A2. It only ties if reinsurance-side figures are entered on a "
    "liability-positive basis (reinsurance assets negative), as in the template.",
    "Claims sheet row 14 links to Premium sheet B18 (a blank row) instead of B15 (the spare "
    "line); the spare line is handled consistently across both methods here.",
    "Life block: header says E = min((3),(1)) but the formula is MIN((3),(2)); the formula "
    "is followed (RI share capped at 50% of the gross amount).",
    "Life technical reserves: the template applies the 50% reinsurance cap to technical "
    "reserves, whereas Article 142(1) states 5% of technical provisions with no reinsurance "
    "deduction. Relevant only if the life section is enabled.",
    "The 'List of Non-Real Assets' on the Equity and A&L sheet is not deducted by any "
    "template formula. The default here is the same; an optional setting can deduct it.",
    "Period labels on the Solvency sheet ('Q4 2023 - Q3 2024', 'December 31st 2023/2024') "
    "are hard-coded in the template; here they are derived from the reporting date.",
    "The spare row (row 15) has no coefficient in the template; amounts entered there "
    "produce no requirement until a coefficient is set in the Custom set.",
]

ASSET_ITEMS = [("a1", "Insurance contract assets", "A1"),
               ("a2", "Reinsurance contract assets", "A2"),
               ("a3", "Bank and cash balances", "A3"),
               ("a4", "Other receivables", "A4"),
               ("a5", "Statutory deposits", "A5"),
               ("a6", "Fixed assets", "A6")]
LIAB_ITEMS = [("l1", "Insurance contract liabilities", "L1"),
              ("l2", "Reinsurance contract liabilities", "L2"),
              ("l3", "Other payables", "L3")]

# IFRS 17 break-up: (key, label, sign used by the template formula, entry hint)
_NEG = "enter as a negative number (template adds this row)"
IFRS_BLOCKS = {
    "g_lrc": ("Liability for Remaining Coverage - Gross", [
        ("upr", "+ UPR", 1, ""), ("dac", "- DAC", -1, ""),
        ("bad_debts", "+ Bad debts", 1, ""), ("prem_rec", "- Premium receivables", -1, ""),
        ("prem_pay", "+ Premium payables", 1, ""), ("ecl", "ECL impact", 1, ""),
        ("loss_comp", "+ Loss component", 1, "")]),
    "r_lrc": ("Asset for Remaining Coverage - Reinsurance", [
        ("upr", "+ UPR", 1, ""), ("dac", "- DAC", -1, ""),
        ("bad_debts", "+ Bad debts", 1, ""), ("prem_rec", "- Premium receivables", -1, ""),
        ("prem_pay", "+ Premium payables", 1, ""), ("ri_default", "+ Reinsurance default", 1, ""),
        ("loss_comp", "+ Loss component", 1, "")]),
    "g_lic": ("Liability for Incurred Claims - Gross", [
        ("oslr", "+ OSLR", 1, ""), ("ibnr", "+ IBNR", 1, ""), ("ulae", "+ ULAE", 1, ""),
        ("enid", "+ ENID", 1, ""), ("discounting", "- Discounting", 1, _NEG),
        ("risk_adj", "+ Risk adjustment", 1, ""), ("claims_pay", "+ Claims payables", 1, ""),
        ("claims_rec", "- Claims receivables", -1, "")]),
    "r_lic": ("Asset for Incurred Claims - Reinsurance", [
        ("oslr", "+ OSLR", 1, ""), ("ibnr", "+ IBNR", 1, ""), ("ulae", "+ ULAE", 1, ""),
        ("enid", "+ ENID", 1, ""), ("discounting", "- Discounting", 1, _NEG),
        ("risk_adj", "+ Risk adjustment", 1, ""), ("claims_pay", "+ Claims payables", 1, ""),
        ("claims_rec", "- Claims receivables", -1, "")]),
}
LIFE_LINES = [("Group life (sum at risk)", 0.001), ("Individual life (sum at risk)", 0.003),
              ("Technical reserves for life", 0.05)]
ADD_MODES = {
    "add_to_s": "Add to total minimum required capital (S + additional)",
    "add_to_z": "Add to required risk capital Z (before the max with BCAR)",
    "memo": "Memo only - not included in S",
}


# =====================================================================================
# 2. DATA MODEL
# =====================================================================================
def _zeros(n: int) -> list:
    return [0.0] * n


@dataclass
class Company:
    company_name: str = ""
    head_office_name: str = ""
    branch_name: str = ""
    head_office_country: str = ""
    branch_country: str = "Kuwait"
    regulator: str = "Insurance Regulatory Unit (IRU), Kuwait"
    period_type: str = "Quarterly"            # Quarterly | Annual
    reporting_period: str = ""
    reporting_date: str = ""                  # ISO yyyy-mm-dd
    financial_year: str = ""
    currency: str = "KWD"
    prepared_by: str = ""
    reviewed_by: str = ""
    approved_by: str = ""


@dataclass
class Settings:
    active_set: str = SET_TEMPLATE
    additional_mode: str = "add_to_s"
    deduct_non_real: bool = False
    user_name: str = ""


@dataclass
class Inputs:
    lob_names: list = field(default_factory=lambda: LOBS + [""])
    gwp: list = field(default_factory=lambda: _zeros(N_ROWS))
    ri_wp: list = field(default_factory=lambda: _zeros(N_ROWS))
    claims_gross: list = field(default_factory=lambda: [[0.0] * 3 for _ in range(N_ROWS)])
    claims_ri: list = field(default_factory=lambda: [[0.0] * 3 for _ in range(N_ROWS)])
    claims_periods: list = field(default_factory=lambda: ["", "", ""])
    claims_confirmed: bool = False
    assets: dict = field(default_factory=lambda: {k: 0.0 for k, _, _ in ASSET_ITEMS})
    liabilities: dict = field(default_factory=lambda: {k: 0.0 for k, _, _ in LIAB_ITEMS})
    non_real: list = field(default_factory=lambda: [["Intangible assets - Software", 0.0]]
                           + [["", 0.0] for _ in range(9)])
    ifrs: dict = field(default_factory=lambda: {
        b: {k: 0.0 for k, _, _, _ in items} for b, (_, items) in IFRS_BLOCKS.items()})
    life_enabled: bool = False
    life: list = field(default_factory=lambda: [[0.0, 0.0] for _ in LIFE_LINES])
    investment_risk: float = 0.0
    s1: float = 0.0
    bcar: float = 0.0
    additional_capital: float = 0.0
    refs: dict = field(default_factory=lambda: {
        "investment_risk": "", "s1": "", "bcar": "", "additional_capital": ""})


def from_dict(cls, d: Optional[dict]):
    """Build a dataclass from a (possibly older / partial) dict, keeping defaults."""
    obj = cls()
    for k, v in (d or {}).items():
        if not hasattr(obj, k):
            continue
        cur = getattr(obj, k)
        if isinstance(cur, dict) and isinstance(v, dict):
            merged = copy.deepcopy(cur)
            for kk, vv in v.items():
                if isinstance(merged.get(kk), dict) and isinstance(vv, dict):
                    merged[kk].update(vv)
                else:
                    merged[kk] = vv
            setattr(obj, k, merged)
        else:
            setattr(obj, k, v)
    if isinstance(obj, Inputs):
        obj.lob_names = (list(obj.lob_names) + [""] * N_ROWS)[:N_ROWS]
        for name in ("gwp", "ri_wp"):
            setattr(obj, name, (list(getattr(obj, name)) + [0.0] * N_ROWS)[:N_ROWS])
        for name in ("claims_gross", "claims_ri"):
            rows = [list(r) + [0.0] * 3 for r in getattr(obj, name)]
            rows += [[0.0] * 3 for _ in range(N_ROWS)]
            setattr(obj, name, [r[:3] for r in rows[:N_ROWS]])
    return obj


def default_coef_sets() -> dict:
    return {
        SET_TEMPLATE: {"premium": list(TEMPLATE_PREMIUM), "claims": list(TEMPLATE_CLAIMS)},
        SET_ART141: {"premium": list(ART141_PREMIUM), "claims": list(ART141_CLAIMS)},
        SET_CUSTOM: {"premium": list(TEMPLATE_PREMIUM), "claims": list(TEMPLATE_CLAIMS)},
    }


# =====================================================================================
# 3. CALCULATION ENGINE  (pure functions - no GUI dependency)
# =====================================================================================
def _f(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def norm_name(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().upper()


def active_rows(inp: Inputs) -> list:
    return [i for i in range(N_ROWS) if norm_name(inp.lob_names[i])]


def calc_premium(inp: Inputs, coefs: dict) -> dict:
    """Article 141 premium method, per line of business (template Solvency!B5:G15)."""
    rows = []
    for i in active_rows(inp):
        gp, ri = _f(inp.gwp[i]), _f(inp.ri_wp[i])
        cap = gp * RI_CAP
        ded = min(ri, cap)
        adj = gp - ded
        c = _f(coefs["premium"][i])
        rows.append(dict(i=i, name=inp.lob_names[i], gross=gp, ri=ri, net=gp - ri, cap=cap,
                         ri_deducted=ded, adjusted=adj, coef=c, required=adj * c,
                         capped=ri > cap + 1e-9))
    keys = ("gross", "ri", "net", "cap", "ri_deducted", "adjusted", "required")
    return {"rows": rows, "totals": {k: sum(r[k] for r in rows) for k in keys}}


def calc_claims(inp: Inputs, coefs: dict) -> dict:
    """Article 141 claims method: three-year average (template Solvency!B21:G63)."""
    rows = []
    for i in active_rows(inp):
        gc = [_f(v) for v in inp.claims_gross[i]]
        rc = [_f(v) for v in inp.claims_ri[i]]
        ag, ar = sum(gc) / 3.0, sum(rc) / 3.0
        cap = ag * RI_CAP
        ded = min(ar, cap)
        adj = ag - ded
        c = _f(coefs["claims"][i])
        rows.append(dict(i=i, name=inp.lob_names[i], gc=gc, rc=rc,
                         net_years=[g - r for g, r in zip(gc, rc)], avg_gross=ag, avg_ri=ar,
                         net=ag - ar, cap=cap, ri_deducted=ded, adjusted=adj, coef=c,
                         required=adj * c, capped=ar > cap + 1e-9))
    keys = ("avg_gross", "avg_ri", "net", "cap", "ri_deducted", "adjusted", "required")
    tot = {k: sum(r[k] for r in rows) for k in keys}
    tot["gc"] = [sum(r["gc"][y] for r in rows) for y in range(3)]
    tot["rc"] = [sum(r["rc"][y] for r in rows) for y in range(3)]
    return {"rows": rows, "totals": tot}


def calc_assets_liabilities(inp: Inputs, settings: Settings) -> dict:
    ta = sum(_f(inp.assets.get(k)) for k, _, _ in ASSET_ITEMS)
    tl = sum(_f(inp.liabilities.get(k)) for k, _, _ in LIAB_ITEMS)
    nr = sum(_f(a) for _, a in inp.non_real)
    net = ta - tl
    return {"total_assets": ta, "total_liabilities": tl, "net_assets": net,
            "non_real": nr, "deducted": settings.deduct_non_real,
            "net_for_solvency": net - nr if settings.deduct_non_real else net}


def ifrs_total(block: str, vals: dict) -> float:
    return sum(sign * _f(vals.get(k)) for k, _, sign, _ in IFRS_BLOCKS[block][1])


def calc_ifrs(inp: Inputs) -> dict:
    t = {b: ifrs_total(b, inp.ifrs[b]) for b in IFRS_BLOCKS}
    net_ins = t["g_lrc"] + t["g_lic"]            # template D26
    net_ri = t["r_lrc"] + t["r_lic"]             # template H26
    a, l = inp.assets, inp.liabilities
    ledger_g = _f(l.get("l1")) - _f(a.get("a1"))
    ledger_r = _f(l.get("l2")) - _f(a.get("a2"))
    has_ifrs = any(abs(_f(v)) > 0 for b in inp.ifrs.values() for v in b.values())
    has_ledger = any(abs(x) > 0 for x in (ledger_g, ledger_r))
    diff = (net_ins + net_ri) - (ledger_g + ledger_r)
    if not has_ifrs and not has_ledger:
        status = "empty"
    else:
        status = "ok" if abs(diff) <= TOL else "mismatch"
    return {"totals": t, "net_insurance_liabilities": net_ins, "net_reinsurance": net_ri,
            "ledger_gross": ledger_g, "ledger_ri": ledger_r, "ledger_total": ledger_g + ledger_r,
            "diff": diff, "diff_gross": net_ins - ledger_g, "diff_ri": net_ri - ledger_r,
            "status": status, "has_ifrs": has_ifrs}


def calc_life(inp: Inputs) -> dict:
    rows = []
    for n, (label, coef) in enumerate(LIFE_LINES):
        b, c = _f(inp.life[n][0]), _f(inp.life[n][1])
        d = b * RI_CAP
        e = min(d, c)
        f = b - e
        rows.append(dict(name=label, gross=b, ri=c, cap=d, deducted=e, net=f, coef=coef,
                         required=f * coef))
    return {"rows": rows, "enabled": inp.life_enabled,
            "total": sum(r["required"] for r in rows) if inp.life_enabled else 0.0}


def calc_capital(inp: Inputs, settings: Settings, s2: float, s3: float, life: float,
                 net_assets: float) -> dict:
    y = max(s2, s3)
    ir = _f(inp.investment_risk)
    add = _f(inp.additional_capital)
    z = y + life + ir
    z_eff = z + add if settings.additional_mode == "add_to_z" else z
    s1v = _f(inp.s1) if USE_S1 else 0.0
    base = max(s1v, _f(inp.bcar), z_eff)
    s = base + add if settings.additional_mode == "add_to_s" else base
    parts = ([("S1", s1v)] if USE_S1 else []) + [("BCAR", _f(inp.bcar)), ("Z", z_eff)]
    binding = max(parts, key=lambda t: t[1])[0]
    return {"s2": s2, "s3": s3, "y": y, "s4": life, "ir": ir, "z": z, "s1": s1v,
            "bcar": _f(inp.bcar), "additional": add, "mode": settings.additional_mode,
            "s": s, "x": net_assets, "surplus": net_assets - s,
            "ratio": (net_assets / s) if s > 0 else None, "binding": binding,
            "premium_binding": s2 >= s3}


def classify_article_144(ratio: Optional[float]) -> dict:
    """Article 144 escalation bands (boundary convention: lower bound inclusive)."""
    if ratio is None:
        return {"band": 0, "level": "info", "title": "Not assessed",
                "text": "No required capital has been computed yet.", "actions": []}
    if ratio >= 1.0:
        return {"band": 0, "level": "ok", "title": "Compliant (100% or above)",
                "text": "Actual solvency margin covers the required solvency margin.",
                "actions": []}
    if ratio >= 0.75:
        return {"band": 1, "level": "warn", "title": "Article 144(1): 75% to below 100%",
                "text": "The company must restore the ratio to at least 100% during the "
                        "next quarter.",
                "actions": ["Restore the ratio to at least 100% within the next quarter."]}
    if ratio >= 0.50:
        return {"band": 2, "level": "warn", "title": "Article 144(2): 50% to below 75%",
                "text": "A corrective plan must be presented to the Unit, setting out the "
                        "steps and the time needed. The same applies if the 75%-100% "
                        "condition is not cured for two consecutive quarters.",
                "actions": ["Present a corrective plan (steps and duration) to the Unit."]}
    if ratio >= 0.25:
        return {"band": 3, "level": "error", "title": "Article 144(3): 25% to below 50%",
                "text": "The Unit may oblige the company to take any or all of the measures "
                        "listed in the Article (also applies where the 50%-75% condition "
                        "is not cured for two consecutive quarters).",
                "actions": ["Increase capital", "Adjust prices", "Reduce costs",
                            "Stop accepting new subscriptions", "Liquidate some assets",
                            "Other agreed measures"]}
    return {"band": 4, "level": "error", "title": "Article 144(4): below 25%",
            "text": "The Unit may appoint a consultant at the company's expense or request "
                    "cancellation of the licence.",
            "actions": ["Consultant may be appointed", "Licence cancellation may be requested"]}


def compare_coef_sets(a: dict, b: dict, names: list) -> list:
    """Row-by-row comparison of two coefficient sets (a = reference, b = other)."""
    out = []
    for i in range(N_ROWS):
        if not norm_name(names[i]) and i < N_ROWS - 1:
            continue
        for method in ("premium", "claims"):
            ca, cb = _f(a[method][i]), _f(b[method][i])
            out.append(dict(i=i, name=names[i] or "(spare line)", method=method, a=ca, b=cb,
                            status="MATCH" if abs(ca - cb) < 1e-9 else "DISCREPANCY",
                            confirm=NEEDS_CONFIRMATION.get(i) == method))
    return out


def coef_compliance(inp: Inputs, active_name: str, coef_sets: dict,
                    strict: Optional[bool] = None) -> dict:
    """Compare the ACTIVE set with Article 141 and word the result carefully."""
    if not (SHOW_DISCREPANCIES if strict is None else strict):
        lab = SET_LABELS[active_name]
        return {"status": "MATCH", "text": f"Coefficient set in use: {lab}.", "diffs": [],
                "confirm": [], "active": active_name, "label": lab}
    act, art = coef_sets[active_name], coef_sets[SET_ART141]
    rows = [r for r in compare_coef_sets(art, act, inp.lob_names)
            if r["i"] in active_rows(inp)]
    diffs = [r for r in rows if r["status"] == "DISCREPANCY"]
    confirm = [r for r in rows if r["confirm"]]
    label = SET_LABELS[active_name]
    if diffs:
        detail = "; ".join(f"{r['name']} ({r['method']}: {r['b']:.0%} vs Art.141 {r['a']:.0%})"
                           for r in diffs)
        text = (f"{label}: NOT confirmed as Article 141 compliant - {len(diffs)} "
                f"coefficient difference(s): {detail}.")
        status = "DISCREPANCY"
    else:
        text = f"{label}: coefficients equal the Article 141 mapping used here."
        if confirm:
            text += (f" {len(confirm)} classification item(s) still need your confirmation "
                     "(see Settings > Coefficients).")
        status = "MATCH"
    return {"status": status, "text": text, "diffs": diffs, "confirm": confirm,
            "active": active_name, "label": label}


# ---- period helpers ---------------------------------------------------------------
def parse_iso(s: str) -> Optional[dt.date]:
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (ValueError, TypeError):
        return None


def quarter_of(d: dt.date) -> int:
    return (d.month - 1) // 3 + 1


def period_label(d: Optional[dt.date], period_type: str) -> str:
    if not d:
        return ""
    return f"Q{quarter_of(d)} {d.year}" if period_type == "Quarterly" else f"FY {d.year}"


def add_months_end(d: dt.date, months: int) -> dt.date:
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    return dt.date(y, m, calendar.monthrange(y, m)[1])


def next_period_date(d: dt.date, period_type: str) -> dt.date:
    return add_months_end(d, 3 if period_type == "Quarterly" else 12)


def claims_year_labels(d: Optional[dt.date]) -> list:
    """Three 12-month windows ending on the reporting quarter (template Premium!R21:T22)."""
    if not d:
        return ["", "", ""]
    start = d - dt.timedelta(days=364)
    return [f"Q{quarter_of(start)}-{start.year - k} to Q{quarter_of(d)}-{d.year - k}"
            for k in (2, 1, 0)]


def premium_window_label(d: Optional[dt.date]) -> str:
    return claims_year_labels(d)[2] if d else ""


# ---- formatting / parsing ----------------------------------------------------------
def parse_num(text: str) -> float:
    """'1,234.5' '(1,234.5)' '1234-' '' -> float (raises ValueError when invalid)."""
    t = str(text).strip().replace(",", "").replace(" ", "").replace("KWD", "")
    t = t.replace("\u00a0", "")
    if t in ("", "-", "--"):
        return 0.0
    neg = False
    if t.startswith("(") and t.endswith(")"):
        neg, t = True, t[1:-1]
    if t.endswith("-"):
        neg, t = True, t[:-1]
    if t.endswith("%"):
        return (-1 if neg else 1) * float(t[:-1]) / 100.0
    v = float(t)
    return -v if neg else v


def fmt(v, dec: int = 3, paren: bool = False) -> str:
    if v is None:
        return "n/a"
    v = float(v)
    if abs(v) < 0.5 * 10 ** (-dec):
        v = 0.0
    s = f"{abs(v):,.{dec}f}"
    if v < 0:
        return f"({s})" if paren else f"-{s}"
    return s


def fmt_pct(v, dec: int = 2) -> str:
    return "n/a" if v is None else f"{v * 100:,.{dec}f}%"


# ---- orchestrator ------------------------------------------------------------------
@dataclass
class Result:
    premium: dict
    claims: dict
    al: dict
    ifrs: dict
    life: dict
    capital: dict
    art144: dict
    compliance: dict
    coef_set: str
    issues: list


def run_all(inp: Inputs, settings: Settings, coef_sets: dict,
            company: Optional[Company] = None, prev_ratio: Optional[float] = None) -> Result:
    cs = coef_sets[settings.active_set]
    prem, clm = calc_premium(inp, cs), calc_claims(inp, cs)
    al = calc_assets_liabilities(inp, settings)
    ifr = calc_ifrs(inp)
    life = calc_life(inp)
    cap = calc_capital(inp, settings, prem["totals"]["required"], clm["totals"]["required"],
                       life["total"], al["net_for_solvency"])
    art = classify_article_144(cap["ratio"])
    if (prev_ratio is not None and cap["ratio"] is not None and prev_ratio < 1.0
            and cap["ratio"] < 1.0):
        art["text"] += (" The previous saved period was also below 100%: escalation for "
                        "two consecutive quarters may apply.")
    comp = coef_compliance(inp, settings.active_set, coef_sets)
    res = Result(prem, clm, al, ifr, life, cap, art, comp, settings.active_set, [])
    res.issues = validate(inp, settings, res, company)
    return res


def validate(inp: Inputs, settings: Settings, res: Result,
             company: Optional[Company] = None) -> list:
    out = []

    def add(level, area, msg):
        out.append({"level": level, "area": area, "msg": msg})

    if company is not None:
        if not company.company_name.strip():
            add("warning", "Company", "Company name is not entered.")
        if not parse_iso(company.reporting_date):
            add("error", "Company", "Reporting date is missing or invalid.")
    if res.compliance["status"] == "DISCREPANCY":
        add("warning", "Coefficients", res.compliance["text"])
    elif res.compliance["confirm"]:
        add("info", "Coefficients", res.compliance["text"])
    any_claims = any(abs(_f(v)) > 0 for r in inp.claims_gross for v in r) or \
        any(abs(_f(v)) > 0 for r in inp.claims_ri for v in r)
    if any_claims and not inp.claims_confirmed:
        add("warning", "Claims", "Three-year claims periods have not been confirmed. Results "
            "are DRAFT until the periods are identified and confirmed on the Claims page.")
    if any_claims:
        for y in range(3):
            if all(abs(_f(inp.claims_gross[i][y])) == 0 for i in range(N_ROWS)) and \
                    any(abs(_f(inp.claims_gross[i][z])) > 0 for i in range(N_ROWS)
                        for z in range(3) if z != y):
                add("warning", "Claims", f"Claims Year {y + 1} has no gross claims while other "
                    "years do - the three-year average will be understated.")
    for i in range(N_ROWS):
        has_amt = any(abs(_f(x)) > 0 for x in
                      [inp.gwp[i], inp.ri_wp[i]] + list(inp.claims_gross[i]) + list(inp.claims_ri[i]))
        if has_amt and not norm_name(inp.lob_names[i]):
            add("error", "Lines", "Amounts entered on the spare line without a line name - "
                "they are excluded from the calculation.")
        if i in active_rows(inp):
            pr = next((r for r in res.premium["rows"] if r["i"] == i), None)
            cl = next((r for r in res.claims["rows"] if r["i"] == i), None)
            if pr and (pr["gross"] or pr["ri"]) and pr["coef"] == 0:
                add("warning", "Premium", f"{pr['name']}: premium entered but coefficient is 0%.")
            if cl and (cl["avg_gross"] or cl["avg_ri"]) and cl["coef"] == 0:
                add("warning", "Claims", f"{cl['name']}: claims entered but coefficient is 0%.")
            if pr and (pr["gross"] < 0 or pr["ri"] < 0):
                add("warning", "Premium", f"{pr['name']}: negative premium figure entered.")
            if pr and pr["capped"]:
                add("info", "Premium", f"{pr['name']}: reinsurance premium exceeds 50% of gross - "
                    "deduction limited to 50%.")
            if cl and cl["capped"]:
                add("info", "Claims", f"{cl['name']}: average reinsurance recoveries exceed 50% of "
                    "average gross claims - deduction limited to 50%.")
    if res.al["net_assets"] < 0:
        add("error", "Net assets", f"Net assets are negative ({fmt(res.al['net_assets'])}).")
    if res.ifrs["status"] == "mismatch":
        add("error", "IFRS 17", f"IFRS 17 breakup does not reconcile to Equity and A&L "
            f"(difference {fmt(res.ifrs['diff'])}).")
    elif res.ifrs["status"] == "empty" and res.al["total_assets"] + res.al["total_liabilities"] > 0:
        add("info", "IFRS 17", "IFRS 17 breakup has not been entered.")
    for key, label in (("investment_risk", "Investment risk"), ("s1", "Minimum capital (S1)"),
                       ("bcar", "BCAR requirement"), ("additional_capital", "Additional capital")):
        if key == "s1" and not USE_S1:
            continue
        if abs(_f(getattr(inp, key))) > 0 and not inp.refs.get(key, "").strip():
            add("warning", "Capital", f"{label} has no source / methodology reference. It must be "
                "user-provided or based on a documented, approved methodology.")
    if inp.life_enabled:
        add("info", "Life", "Life section is enabled - general insurance branches normally leave "
            "it disabled.")
    if res.al["deducted"]:
        add("info", "Net assets", "Non-real assets are deducted from net assets (differs from "
            "the template, which does not deduct them).")
    r = res.capital["ratio"]
    if r is not None and r < 1.0:
        add("error", "Solvency", f"Solvency ratio {fmt_pct(r)} is below 100%. {res.art144['title']}.")
    if res.capital["s"] <= 0:
        add("info", "Solvency", "Required capital is zero - solvency ratio cannot be computed.")
    return out


# ---- security (coefficient administration PIN) -----------------------------------------
def hash_pin(pin: str, salt: Optional[bytes] = None) -> tuple:
    salt = salt or secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, 200_000)
    return salt.hex(), h.hex()


def verify_pin(pin: str, salt_hex: str, hash_hex: str) -> bool:
    _, h = hash_pin(pin, bytes.fromhex(salt_hex))
    return secrets.compare_digest(h, hash_hex)


# =====================================================================================
# 4. SQLITE DATABASE
# =====================================================================================
def default_db_path() -> Path:
    env = os.environ.get("SOLVENCY_DB")
    if env:
        return Path(env)
    base = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
    if os.access(base, os.W_OK):
        return base / "solvency_data.db"
    alt = Path.home() / ".kuwait_solvency"
    alt.mkdir(parents=True, exist_ok=True)
    return alt / "solvency_data.db"


class Database:
    """Local SQLite store: company profile, saved periods, custom coefficients, audit trail."""

    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else default_db_path()
        self.con = sqlite3.connect(str(self.path))
        self.con.row_factory = sqlite3.Row
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS periods(
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE,
                reporting_date TEXT, payload TEXT, updated_at TEXT);
            CREATE TABLE IF NOT EXISTS coef_sets(
                name TEXT, method TEXT, idx INTEGER, value REAL,
                PRIMARY KEY(name, method, idx));
            CREATE TABLE IF NOT EXISTS audit_log(
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, user TEXT, action TEXT,
                entity TEXT, field TEXT, old_value TEXT, new_value TEXT, detail TEXT);
            CREATE TABLE IF NOT EXISTS snapshots(
                id INTEGER PRIMARY KEY AUTOINCREMENT, period_name TEXT, reporting_date TEXT,
                coef_set TEXT, net_assets REAL, required REAL, ratio REAL, saved_at TEXT);
        """)
        self.con.commit()

    @staticmethod
    def now() -> str:
        return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # key / value
    def get(self, key: str, default=None):
        row = self.con.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except (TypeError, ValueError):
            return default

    def set(self, key: str, value) -> None:
        self.con.execute("INSERT OR REPLACE INTO kv(key,value) VALUES(?,?)",
                         (key, json.dumps(value)))
        self.con.commit()

    # audit trail
    def audit(self, user: str, action: str, entity: str = "", field_: str = "",
              old: Any = "", new: Any = "", detail: str = "") -> None:
        self.con.execute(
            "INSERT INTO audit_log(ts,user,action,entity,field,old_value,new_value,detail) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (self.now(), user or "", action, entity, field_, str(old), str(new), detail))
        self.con.commit()

    def audit_rows(self, text: str = "", limit: int = 2000) -> list:
        q = "SELECT * FROM audit_log"
        args: list = []
        if text:
            q += (" WHERE action LIKE ? OR entity LIKE ? OR field LIKE ? OR user LIKE ? "
                  "OR detail LIKE ?")
            args = [f"%{text}%"] * 5
        q += " ORDER BY id DESC LIMIT ?"
        return [dict(r) for r in self.con.execute(q, args + [limit]).fetchall()]

    # saved periods
    def save_period(self, name: str, reporting_date: str, payload: dict) -> None:
        self.con.execute(
            "INSERT INTO periods(name,reporting_date,payload,updated_at) VALUES(?,?,?,?) "
            "ON CONFLICT(name) DO UPDATE SET reporting_date=excluded.reporting_date, "
            "payload=excluded.payload, updated_at=excluded.updated_at",
            (name, reporting_date, json.dumps(payload), self.now()))
        self.con.commit()

    def list_periods(self) -> list:
        return [dict(r) for r in self.con.execute(
            "SELECT name,reporting_date,updated_at FROM periods ORDER BY reporting_date DESC,"
            " name").fetchall()]

    def load_period(self, name: str) -> Optional[dict]:
        row = self.con.execute("SELECT payload FROM periods WHERE name=?", (name,)).fetchone()
        return json.loads(row["payload"]) if row else None

    def delete_period(self, name: str) -> None:
        self.con.execute("DELETE FROM periods WHERE name=?", (name,))
        self.con.commit()

    # coefficient sets (only the editable CUSTOM set is stored)
    def save_custom_coefs(self, coefs: dict) -> None:
        self.con.execute("DELETE FROM coef_sets WHERE name=?", (SET_CUSTOM,))
        for method in ("premium", "claims"):
            for i, v in enumerate(coefs[method]):
                self.con.execute("INSERT INTO coef_sets VALUES(?,?,?,?)",
                                 (SET_CUSTOM, method, i, float(v)))
        self.con.commit()

    def load_custom_coefs(self) -> Optional[dict]:
        rows = self.con.execute("SELECT method,idx,value FROM coef_sets WHERE name=?",
                                (SET_CUSTOM,)).fetchall()
        if not rows:
            return None
        out = {"premium": list(TEMPLATE_PREMIUM), "claims": list(TEMPLATE_CLAIMS)}
        for r in rows:
            if 0 <= r["idx"] < N_ROWS:
                out[r["method"]][r["idx"]] = r["value"]
        return out

    # solvency snapshots (for Article 144 consecutive-quarter check)
    def save_snapshot(self, period_name: str, reporting_date: str, coef_set: str,
                      net_assets: float, required: float, ratio: Optional[float]) -> None:
        self.con.execute("DELETE FROM snapshots WHERE period_name=?", (period_name,))
        self.con.execute(
            "INSERT INTO snapshots(period_name,reporting_date,coef_set,net_assets,required,"
            "ratio,saved_at) VALUES(?,?,?,?,?,?,?)",
            (period_name, reporting_date, coef_set, net_assets, required, ratio, self.now()))
        self.con.commit()

    def previous_snapshot(self, reporting_date: str) -> Optional[dict]:
        row = self.con.execute(
            "SELECT * FROM snapshots WHERE reporting_date < ? ORDER BY reporting_date DESC "
            "LIMIT 1", (reporting_date,)).fetchone()
        return dict(row) if row else None

    def snapshots(self) -> list:
        return [dict(r) for r in self.con.execute(
            "SELECT * FROM snapshots ORDER BY reporting_date").fetchall()]

    def close(self) -> None:
        self.con.close()


# =====================================================================================
# 5. EXCEL IMPORT  (reads the existing Kuwait Solvency template layout)
# =====================================================================================
@dataclass
class ImportReport:
    sections: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    coefs: Optional[dict] = None
    valuation_date: Optional[dt.date] = None
    spare_name: str = ""


class _LineMapper:
    """Maps workbook line names to the 10 fixed rows (9 template lines + spare)."""

    def __init__(self, rep: ImportReport):
        self.known = {norm_name(n): i for i, n in enumerate(LOBS)}
        self.spare_name = ""
        self.rep = rep

    def idx(self, name) -> Optional[int]:
        n = norm_name(name)
        if not n:
            return None
        if n in self.known:
            return self.known[n]
        if not self.spare_name or norm_name(self.spare_name) == n:
            self.spare_name = str(name).strip()
            return N_ROWS - 1
        self.rep.warnings.append(f"Line '{name}' is not one of the template lines and the "
                                 "spare row is already used - skipped.")
        return None


def _num(v, rep: ImportReport, where: str) -> float:
    if v is None or v == "":
        return 0.0
    if isinstance(v, bool):
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return parse_num(v)
        except ValueError:
            rep.warnings.append(f"{where}: '{v}' is not numeric - treated as 0.")
    return 0.0


def read_template_workbook(path: str) -> ImportReport:
    """Read inputs from the Kuwait Solvency template (.xlsx/.xlsm). Cached values are used,
    so a workbook saved by Excel with its formulas calculated imports correctly."""
    import openpyxl
    rep = ImportReport()
    wb = openpyxl.load_workbook(path, data_only=True)
    sheets = {norm_name(ws.title): ws for ws in wb.worksheets}

    def sh(name):
        ws = sheets.get(norm_name(name))
        if ws is None:
            rep.warnings.append(f"Sheet '{name}' not found - that section was not imported.")
        return ws

    mapper = _LineMapper(rep)
    prem_rows: dict = {}                       # workbook row -> idx
    ws = sh("Premium Non-Life")
    if ws is not None:
        gwp, riw = _zeros(N_ROWS), _zeros(N_ROWS)
        for r in range(6, 16):
            name = ws.cell(r, 2).value or ws.cell(r, 5).value
            i = mapper.idx(name)
            if i is None:
                continue
            prem_rows[r] = i
            gwp[i] = _num(ws.cell(r, 6).value, rep, f"Premium F{r}")
            riw[i] = _num(ws.cell(r, 9).value, rep, f"Premium I{r}")
        rep.sections["premium"] = {"gwp": gwp, "ri_wp": riw}
        v = ws["C2"].value
        if isinstance(v, dt.date):
            rep.valuation_date = v.date() if isinstance(v, dt.datetime) else v
        else:
            rep.notes.append("Valuation date (Premium C2) is blank in the workbook - set the "
                             "reporting date on the Company Information page.")
    ws = sh("Claims Non-Life")
    if ws is not None:
        gc = [[0.0] * 3 for _ in range(N_ROWS)]
        rc = [[0.0] * 3 for _ in range(N_ROWS)]
        for r in range(5, 15):
            name = ws.cell(r, 2).value or ws.cell(r, 7).value
            i = mapper.idx(name)
            if i is None:
                continue
            for y in range(3):
                gc[i][y] = _num(ws.cell(r, 8 + y).value, rep, f"Claims {r},{8 + y}")
                rc[i][y] = _num(ws.cell(r, 13 + y).value, rep, f"Claims {r},{13 + y}")
        labels = [str(ws.cell(3, 8 + y).value or "").strip() for y in range(3)]
        rep.sections["claims"] = {"claims_gross": gc, "claims_ri": rc,
                                  "claims_periods": labels}
        rep.notes.append("Claims periods are NOT treated as confirmed on import - confirm "
                         "the three years on the Claims page.")
    ws = sh("Equity and A&L")
    if ws is not None:
        assets = {k: _num(ws.cell(4 + n, 4).value, rep, f"Equity D{4 + n}")
                  for n, (k, _, _) in enumerate(ASSET_ITEMS)}
        liabs = {k: _num(ws.cell(12 + n, 4).value, rep, f"Equity D{12 + n}")
                 for n, (k, _, _) in enumerate(LIAB_ITEMS)}
        nr = []
        for r in range(3, 16):
            nm, am = ws.cell(r, 7).value, _num(ws.cell(r, 8).value, rep, f"Equity H{r}")
            if (nm and str(nm).strip()) or am:
                nr.append([str(nm or "").strip(), am])
        if len(nr) > 10:
            rep.warnings.append("More than 10 non-real asset rows found - only the first 10 "
                                "were imported.")
        nr = (nr[:10] + [["", 0.0] for _ in range(10)])[:10]
        rep.sections["equity"] = {"assets": assets, "liabilities": liabs, "non_real": nr}
    ws = sh("IFRS 17 Breakup")
    if ws is not None:
        out = {}
        spec = {"g_lrc": (4, 4), "r_lrc": (8, 4), "g_lic": (4, 15), "r_lic": (8, 15)}
        for b, (col, row0) in spec.items():
            out[b] = {k: _num(ws.cell(row0 + n, col).value, rep, f"IFRS {b} row {row0 + n}")
                      for n, (k, _, _, _) in enumerate(IFRS_BLOCKS[b][1])}
        rep.sections["ifrs"] = out
    ws = sh("Solvency")
    if ws is not None:
        life = [[_num(ws.cell(69 + n, 2).value, rep, f"Solvency B{69 + n}"),
                 _num(ws.cell(69 + n, 3).value, rep, f"Solvency C{69 + n}")]
                for n in range(3)]
        rep.sections["capital"] = {
            "life": life, "investment_risk": _num(ws["D98"].value, rep, "Solvency D98"),
            "s1": _num(ws["D100"].value, rep, "Solvency D100"),
            "bcar": _num(ws["D101"].value, rep, "Solvency D101")}
        if any(abs(x) > 0 for row in life for x in row):
            rep.warnings.append("Life figures were found in the workbook. They were imported "
                                "but the life section stays disabled - enable it on the "
                                "Investment Risk and Capital page if required.")
        if prem_rows:
            pc, cc = list(TEMPLATE_PREMIUM), list(TEMPLATE_CLAIMS)
            seen = False
            for r, i in prem_rows.items():
                p, c = ws.cell(r - 1, 6).value, ws.cell(r + 47, 6).value
                if isinstance(p, (int, float)):
                    pc[i], seen = float(p), True
                if isinstance(c, (int, float)):
                    cc[i], seen = float(c), True
            if seen:
                rep.coefs = {"premium": pc, "claims": cc}
    rep.spare_name = mapper.spare_name
    return rep


def apply_import(inp: Inputs, rep: ImportReport, sections: set) -> list:
    """Overwrite the chosen sections of `inp` with the import; returns summary lines."""
    lines = []
    spare = rep.spare_name
    if spare and (sections & {"premium", "claims"}):
        inp.lob_names[N_ROWS - 1] = spare
    for sec in ("premium", "claims", "equity", "ifrs", "capital"):
        if sec not in sections or sec not in rep.sections:
            continue
        d = rep.sections[sec]
        if sec == "premium":
            inp.gwp, inp.ri_wp = list(d["gwp"]), list(d["ri_wp"])
            lines.append(f"Premium: gross {fmt(sum(d['gwp']))}, reinsurance {fmt(sum(d['ri_wp']))}")
        elif sec == "claims":
            inp.claims_gross = [list(r) for r in d["claims_gross"]]
            inp.claims_ri = [list(r) for r in d["claims_ri"]]
            if any(d["claims_periods"]):
                inp.claims_periods = list(d["claims_periods"])
            inp.claims_confirmed = False
            lines.append("Claims: gross "
                         f"{fmt(sum(sum(r) for r in d['claims_gross']))} (3 years), reinsurance "
                         f"{fmt(sum(sum(r) for r in d['claims_ri']))}")
        elif sec == "equity":
            inp.assets, inp.liabilities = dict(d["assets"]), dict(d["liabilities"])
            inp.non_real = [list(r) for r in d["non_real"]]
            lines.append(f"Net assets: assets {fmt(sum(d['assets'].values()))}, liabilities "
                         f"{fmt(sum(d['liabilities'].values()))}")
        elif sec == "ifrs":
            inp.ifrs = {b: dict(v) for b, v in d.items()}
            lines.append("IFRS 17 breakup: four blocks imported")
        elif sec == "capital":
            inp.life = [list(r) for r in d["life"]]
            inp.investment_risk, inp.bcar = d["investment_risk"], d["bcar"]
            inp.s1 = d["s1"] if USE_S1 else 0.0
            lines.append(f"Capital: investment risk {fmt(d['investment_risk'])}, "
                         + (f"S1 {fmt(d['s1'])}, " if USE_S1 else "")
                         + f"BCAR {fmt(d['bcar'])}")
    return lines


# =====================================================================================
# 6. REPORTS  (one report model -> Excel, Word, PDF) AND CHARTS
# =====================================================================================
PASTEL = dict(blue="#A8C8F0", blue_d="#4F7FC4", mint="#B8EBD3", mint_d="#3E9D78",
              lav="#D9CCF2", lav_d="#7E64B8", grey="#F2F4F8", text="#2F3B52",
              peach="#F9D5C0", red="#F5B8B8", red_d="#C0504D", amber="#FFE9B3",
              amber_d="#B7791F", white="#FFFFFF", line="#D5DCE8")


@dataclass
class RTable:
    title: str
    header: list
    rows: list
    align: Optional[list] = None
    total_row: bool = False


@dataclass
class RSection:
    heading: str
    paras: list = field(default_factory=list)
    tables: list = field(default_factory=list)
    image: Optional[str] = None


@dataclass
class ReportModel:
    title: str
    subtitle: str
    meta: list
    sections: list
    signoff: list = field(default_factory=list)


def _n(v) -> str:
    return fmt(v, 3, paren=True)


def claims_labels(company: Company, inp: Inputs) -> list:
    d = parse_iso(company.reporting_date)
    auto = claims_year_labels(d)
    return [inp.claims_periods[y].strip() or auto[y] or f"Year {y + 1}" for y in range(3)]


def draw_lob_chart(ax, res: Result) -> None:
    P, C = res.premium["rows"], res.claims["rows"]
    names = [r["name"] for r in P][::-1]
    pv = [r["required"] for r in P][::-1]
    cv = [next((c["required"] for c in C if c["i"] == r["i"]), 0.0) for r in P][::-1]
    if not names or (max(pv + cv, default=0) == 0 and min(pv + cv, default=0) == 0):
        ax.text(0.5, 0.5, "Enter premium and claims data\nto see the requirement by line",
                ha="center", va="center", color=PASTEL["text"], fontsize=10,
                transform=ax.transAxes)
        ax.set_axis_off()
        return
    y = list(range(len(names)))
    h = 0.38
    b1 = ax.barh([k + h / 2 for k in y], pv, h, color=PASTEL["blue"],
                 edgecolor=PASTEL["blue_d"], label="Premium method")
    b2 = ax.barh([k - h / 2 for k in y], cv, h, color=PASTEL["lav"],
                 edgecolor=PASTEL["lav_d"], label="Claims method")
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=8, color=PASTEL["text"])
    for bars in (b1, b2):
        ax.bar_label(bars, labels=[f"{b.get_width():,.0f}" for b in bars], padding=2,
                     fontsize=7, color=PASTEL["text"])
    ax.set_title("Required solvency by line of business (KWD)", fontsize=10,
                 color=PASTEL["text"], loc="left")
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    ax.grid(axis="x", color=PASTEL["line"], linewidth=0.6)
    ax.set_axisbelow(True)
    ax.margins(x=0.18)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="x", labelsize=8, colors=PASTEL["text"])


def draw_capital_chart(ax, res: Result) -> None:
    c = res.capital
    labels = ["Net assets\n(X)", "Premium\n(S2)", "Claims\n(S3)", "Total required\n(S)"]
    vals = [c["x"], c["s2"], c["s3"], c["s"]]
    cols = [PASTEL["mint"] if c["x"] >= 0 else PASTEL["red"], PASTEL["blue"],
            PASTEL["lav"], PASTEL["peach"]]
    edges = [PASTEL["mint_d"] if c["x"] >= 0 else PASTEL["red_d"], PASTEL["blue_d"],
             PASTEL["lav_d"], PASTEL["amber_d"]]
    bars = ax.bar(labels, vals, color=cols, edgecolor=edges, width=0.55)
    ax.bar_label(bars, labels=[f"{v:,.0f}" for v in vals], padding=3, fontsize=8,
                 color=PASTEL["text"])
    ratio = fmt_pct(c["ratio"]) if c["ratio"] is not None else "n/a"
    ax.set_title(f"Net assets vs required capital (KWD) - ratio {ratio}", fontsize=10,
                 color=PASTEL["text"], loc="left")
    ax.axhline(0, color=PASTEL["text"], linewidth=0.6)
    ax.grid(axis="y", color=PASTEL["line"], linewidth=0.6)
    ax.set_axisbelow(True)
    ax.margins(y=0.15)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(labelsize=8, colors=PASTEL["text"])


def save_report_chart(res: Result, path: str) -> str:
    fig = Figure(figsize=(11.5, 3.9), dpi=150)
    fig.patch.set_facecolor("white")
    ax1, ax2 = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1.2, 1]})
    draw_lob_chart(ax1, res)
    draw_capital_chart(ax2, res)
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor="white")
    return path


def build_full_report(company: Company, inp: Inputs, settings: Settings, res: Result,
                      coef_sets: dict, chart_path: Optional[str] = None) -> ReportModel:
    c, cap = company, res.capital
    labels = claims_labels(company, inp)
    draft = any(i["area"] == "Claims" and "not been confirmed" in i["msg"] for i in res.issues)
    meta = [("Company", c.company_name or "-"), ("Head office", c.head_office_name or "-"),
            ("Branch", c.branch_name or "-"),
            ("Country of head office", c.head_office_country or "-"),
            ("Country of branch", c.branch_country or "-"),
            ("Regulatory authority", c.regulator or "-"),
            ("Reporting period", f"{c.reporting_period or '-'} ({c.period_type})"),
            ("Reporting date", c.reporting_date or "-"),
            ("Financial year", c.financial_year or "-"), ("Currency", c.currency or "KWD"),
            ("Coefficient set used", SET_LABELS[settings.active_set])]
    secs = []
    s1 = RSection("1. Executive summary")
    if draft:
        s1.paras.append("DRAFT - the three-year claims periods have not been confirmed by the "
                        "user; the claims-method result must not be relied on until they are.")
    s1.paras.append("Coefficient status: " + res.compliance["text"])
    s1.paras.append("Article 144 status: " + res.art144["title"] + ". " + res.art144["text"])
    rows = [["Total assets (A)", _n(res.al["total_assets"])],
            ["Total liabilities (L)", _n(res.al["total_liabilities"])],
            ["Net assets / (liability) (X = A - L)", _n(res.al["net_assets"])]]
    if res.al["deducted"]:
        rows.append(["Net assets after non-real assets deduction (used as X)",
                     _n(res.al["net_for_solvency"])])
    rows += [["Premium method requirement (S2)", _n(cap["s2"])],
             ["Claims method requirement (S3)", _n(cap["s3"])],
             ["Non-life requirement Y = max(S2, S3)", _n(cap["y"])],
             ["Life requirement (S4)", _n(cap["s4"])],
             ["Investment risk (IR)", _n(cap["ir"])],
             ["Required risk capital Z = Y + S4 + IR", _n(cap["z"])],
             *([["Minimum capital requirement (S1)", _n(cap["s1"])]] if USE_S1 else []),
             ["BCAR capital requirement", _n(cap["bcar"])],
             ["Additional capital requirement (" + ADD_MODES[cap["mode"]] + ")",
              _n(cap["additional"])],
             ["Total minimum required capital (S)", _n(cap["s"])],
             ["Surplus / (deficit) (X - S)", _n(cap["surplus"])],
             ["Solvency ratio (X / S)", fmt_pct(cap["ratio"])]]
    s1.tables.append(RTable("Key figures (KWD)", ["Item", "Amount"], rows, ["l", "r"]))
    if chart_path:
        s1.image = chart_path
    secs.append(s1)

    p = res.premium
    t = [[r["name"], _n(r["gross"]), _n(r["ri"]), _n(r["net"]), _n(r["cap"]),
          _n(r["ri_deducted"]), _n(r["adjusted"]), fmt_pct(r["coef"], 1), _n(r["required"])]
         for r in p["rows"]]
    tt = p["totals"]
    t.append(["TOTAL", _n(tt["gross"]), _n(tt["ri"]), _n(tt["net"]), _n(tt["cap"]),
              _n(tt["ri_deducted"]), _n(tt["adjusted"]), "", _n(tt["required"])])
    s2 = RSection("2. Premium method (Article 141 - first)", [
        "Net written premium = gross - reinsurance. Adjusted net premium = gross - min(RI, "
        "50% of gross). Required solvency = adjusted net premium x coefficient, per line. "
        f"Period: {premium_window_label(parse_iso(c.reporting_date)) or 'not set'}."])
    s2.tables.append(RTable("Premium method workings (KWD)",
                            ["Line of business", "Gross written", "RI written", "Net written",
                             "50% of gross", "RI deducted", "Adjusted net", "Coef.",
                             "Required solvency"], t, total_row=True))
    secs.append(s2)

    cl = res.claims
    t1 = [[r["name"]] + [_n(v) for v in r["gc"]] + [_n(v) for v in r["rc"]] for r in cl["rows"]]
    ct = cl["totals"]
    t1.append(["TOTAL"] + [_n(v) for v in ct["gc"]] + [_n(v) for v in ct["rc"]])
    t2 = [[r["name"], _n(r["avg_gross"]), _n(r["avg_ri"]), _n(r["net"]), _n(r["cap"]),
           _n(r["adjusted"]), fmt_pct(r["coef"], 1), _n(r["required"])] for r in cl["rows"]]
    t2.append(["TOTAL", _n(ct["avg_gross"]), _n(ct["avg_ri"]), _n(ct["net"]), _n(ct["cap"]),
               _n(ct["adjusted"]), "", _n(ct["required"])])
    s3 = RSection("3. Claims method (Article 141 - second)", [
        "Average gross claims and recoveries over the three historical years below. Adjusted "
        "net claims = average gross - min(average RI, 50% of average gross). Required "
        "solvency = adjusted net claims x coefficient. Periods: "
        + "; ".join(f"Year {k + 1} = {labels[k]}" for k in range(3))
        + (". Periods confirmed by user." if inp.claims_confirmed else
           ". Periods NOT yet confirmed by the user.")])
    s3.tables.append(RTable("Claims paid by year (KWD)",
                            ["Line of business"] + [f"Gross - Y{k + 1}" for k in range(3)]
                            + [f"RI - Y{k + 1}" for k in range(3)], t1, total_row=True))
    s3.tables.append(RTable("Claims method workings (KWD)",
                            ["Line of business", "Avg gross claims", "Avg RI recoveries",
                             "Net claims", "50% of avg gross", "Adjusted net claims", "Coef.",
                             "Required solvency"], t2, total_row=True))
    secs.append(s3)

    a, l = inp.assets, inp.liabilities
    t = [[f"{ref}  {name}", _n(a[k])] for k, name, ref in ASSET_ITEMS]
    t.append(["A  Total assets", _n(res.al["total_assets"])])
    t += [[f"{ref}  {name}", _n(l[k])] for k, name, ref in LIAB_ITEMS]
    t += [["L  Total liabilities", _n(res.al["total_liabilities"])],
          ["X  Net assets / (liability)", _n(res.al["net_assets"])]]
    s4 = RSection("4. Net assets and liabilities")
    if res.al["net_assets"] < 0:
        s4.paras.append("WARNING: net assets are negative.")
    s4.tables.append(RTable("Equity and A&L (KWD)", ["Class", "Amount"], t, ["l", "r"]))
    nr = [[n or "(unnamed)", _n(v)] for n, v in inp.non_real if n or v]
    if nr:
        s4.tables.append(RTable("Non-real assets (information; deducted only if the setting "
                                "is on)", ["Asset", "Amount"], nr, ["l", "r"]))
    secs.append(s4)

    s5 = RSection("5. IFRS 17 breakup and reconciliation")
    for b, (title, items) in IFRS_BLOCKS.items():
        rows = [[lab, _n(inp.ifrs[b][k])] for k, lab, _, _ in items]
        rows.append([title.split(" - ")[0], _n(res.ifrs["totals"][b])])
        s5.tables.append(RTable(title + " (KWD)", ["Particulars", "Amount"], rows, ["l", "r"],
                                total_row=True))
    f = res.ifrs
    s5.tables.append(RTable("Reconciliation to Equity and A&L (template check)",
                            ["Item", "Amount"],
                            [["Net insurance contract liabilities (LRC + LIC, gross)",
                              _n(f["net_insurance_liabilities"])],
                             ["Net reinsurance contract assets (LRC + LIC, RI)",
                              _n(f["net_reinsurance"])],
                             ["IFRS 17 total", _n(f["net_insurance_liabilities"] + f["net_reinsurance"])],
                             ["Equity and A&L: L1 + L2 - A1 - A2", _n(f["ledger_total"])],
                             ["Difference", _n(f["diff"])],
                             ["Status", {"ok": "RECONCILED", "mismatch": "DIFFERENCE",
                                         "empty": "No data"}[f["status"]]]], ["l", "r"]))
    secs.append(s5)

    s6 = RSection("6. Investment risk and capital")
    if res.life["enabled"]:
        rows = [[r["name"], _n(r["gross"]), _n(r["ri"]), _n(r["cap"]), _n(r["deducted"]),
                 _n(r["net"]), fmt_pct(r["coef"], 1), _n(r["required"])]
                for r in res.life["rows"]]
        s6.tables.append(RTable("Life insurance requirement (S4)",
                                ["Line", "Gross", "RI", "50% of gross", "RI deducted", "Net",
                                 "Coef.", "Required"], rows))
    else:
        s6.paras.append("Life section disabled (general insurance branch) - S4 = 0.")
    refs = inp.refs
    s6.tables.append(RTable("Capital inputs and source references",
                            ["Input", "Amount", "Source / methodology reference"],
                            [["Investment risk (IR)", _n(cap["ir"]), refs.get("investment_risk", "")],
                             *([["Minimum capital requirement (S1)", _n(cap["s1"]),
                                 refs.get("s1", "")]] if USE_S1 else []),
                             ["BCAR capital requirement", _n(cap["bcar"]), refs.get("bcar", "")],
                             ["Additional capital", _n(cap["additional"]),
                              refs.get("additional_capital", "")]], ["l", "r", "l"]))
    s6.paras.append(f"Binding component of S: {cap['binding']}"
                    + (" (before additional capital)." if cap["mode"] == "add_to_s" else "."))
    secs.append(s6)

    if SHOW_DISCREPANCIES:
        secs.append(build_coef_section(inp, settings, coef_sets, "7. Coefficient comparison"))
    else:
        secs.append(build_coef_applied_section(inp, settings, coef_sets, "7. Coefficients applied"))

    s8 = RSection("8. Validation findings")
    if res.issues:
        s8.tables.append(RTable("Findings", ["Level", "Area", "Message"],
                                [[i["level"].upper(), i["area"], i["msg"]] for i in res.issues],
                                ["l", "l", "l"]))
    else:
        s8.paras.append("No validation findings.")
    secs.append(s8)
    s9 = RSection("9. Template observations", TEMPLATE_NOTES)
    secs.append(s9)
    sign = [["Prepared by", c.prepared_by, "", ""], ["Reviewed by", c.reviewed_by, "", ""],
            ["Approved by", c.approved_by, "", ""]]
    return ReportModel("Solvency Margin Report", f"{c.company_name} - {c.branch_name}".strip(" -"),
                       meta, secs, sign)


def build_coef_section(inp: Inputs, settings: Settings, coef_sets: dict,
                       heading: str) -> RSection:
    tpl, art, cus = coef_sets[SET_TEMPLATE], coef_sets[SET_ART141], coef_sets[SET_CUSTOM]
    rows, n_diff = [], 0
    for r in compare_coef_sets(art, tpl, inp.lob_names):
        i, m = r["i"], r["method"]
        if i not in active_rows(inp):
            continue
        n_diff += r["status"] == "DISCREPANCY"
        status = r["status"] + (" - interpretation needed" if r["confirm"] else "")
        rows.append([r["name"], m.title(), fmt_pct(r["b"], 1), fmt_pct(r["a"], 1),
                     fmt_pct(_f(cus[m][i]), 1), status,
                     BASIS[i][0 if m == "premium" else 1]])
    sec = RSection(heading, [
        f"Active set: {SET_LABELS[settings.active_set]}. Template vs Article 141: {n_diff} "
        "coefficient difference(s). A calculation using the template set is not presented as "
        "Article 141 compliant until these are resolved."])
    sec.tables.append(RTable("Template vs Article 141 coefficients",
                             ["Line", "Method", "Template", "Article 141", "Custom",
                              "Template vs Art. 141", "Article 141 basis"], rows,
                             ["l", "l", "r", "r", "r", "l", "l"]))
    notes = [f"{BASIS[i][2]}" for i in active_rows(inp) if BASIS[i][2]]
    if notes:
        sec.paras.extend(["Classification note: " + t for t in notes])
    return sec


def build_coef_applied_section(inp: Inputs, settings: Settings, coef_sets: dict,
                               heading: str) -> RSection:
    cs = coef_sets[settings.active_set]
    rows = [[inp.lob_names[i] or "(spare line)", fmt_pct(_f(cs["premium"][i]), 1),
             fmt_pct(_f(cs["claims"][i]), 1)] for i in active_rows(inp)]
    sec = RSection(heading, [f"Coefficient set used: {SET_LABELS[settings.active_set]}."])
    sec.tables.append(RTable("Coefficients applied", ["Line", "Premium method", "Claims method"],
                             rows, ["l", "r", "r"]))
    return sec


def build_coef_report(company: Company, inp: Inputs, settings: Settings, res: Result,
                      coef_sets: dict) -> ReportModel:
    sec = build_coef_section(inp, settings, coef_sets, "Coefficient comparison")
    sec2 = RSection("Template observations", TEMPLATE_NOTES)
    meta = [("Company", company.company_name or "-"),
            ("Reporting date", company.reporting_date or "-"),
            ("Active coefficient set", SET_LABELS[settings.active_set])]
    return ReportModel("Coefficient Comparison Report - Template vs Article 141",
                       company.company_name, meta, [sec, sec2], [])


# ---- Excel: full workbook with live formulas ---------------------------------------------
def export_full_excel(path: str, company: Company, inp: Inputs, settings: Settings,
                      res: Result, coef_sets: dict) -> None:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter as CL

    NUM = '#,##0.000;[Red](#,##0.000);"-"'
    PCT = "0.00%"
    HF = PatternFill("solid", fgColor="CFE0F7")
    TF = PatternFill("solid", fgColor="E6F6EE")
    LF = PatternFill("solid", fgColor="EDE7F8")
    blue = Font(color="0000FF")
    bold = Font(bold=True)
    wb = openpyxl.Workbook()

    def sheet(name, first=False):
        ws = wb.active if first else wb.create_sheet()
        ws.title = name
        ws.sheet_view.showGridLines = False
        return ws

    def hdr(ws, row, values, col0=1):
        for k, v in enumerate(values):
            c = ws.cell(row, col0 + k, v)
            c.font, c.fill = bold, HF
            c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        ws.row_dimensions[row].height = 34

    def put(ws, row, col, v, fmt_=None, inp_=False, b=False, fill=None):
        c = ws.cell(row, col, v)
        if fmt_:
            c.number_format = fmt_
        if inp_:
            c.font = blue
        if b:
            c.font = bold
        if fill:
            c.fill = fill
        return c

    # --- Premium
    wp = sheet("Premium Method")
    wp["A1"], wp["A1"].font = "Premium method - Article 141 (first)", Font(bold=True, size=13)
    wp["A2"] = f"Coefficient set: {SET_LABELS[settings.active_set]}"
    wp["A3"] = f"Period: {premium_window_label(parse_iso(company.reporting_date))}"
    hdr(wp, 5, ["Line of business", "Gross written premium (GP)", "RI written premium (RI)",
                "Net written premium = GP - RI", "50% of GP", "RI deducted = MIN(RI, 50% GP)",
                "Adjusted net premium = GP - deducted", "Coefficient", "Required solvency"])
    r0 = 6
    for k, row in enumerate(res.premium["rows"]):
        r = r0 + k
        put(wp, r, 1, row["name"])
        put(wp, r, 2, row["gross"], NUM, True)
        put(wp, r, 3, row["ri"], NUM, True)
        put(wp, r, 4, f"=B{r}-C{r}", NUM)
        put(wp, r, 5, f"=B{r}*{RI_CAP}", NUM)
        put(wp, r, 6, f"=MIN(C{r},E{r})", NUM)
        put(wp, r, 7, f"=B{r}-F{r}", NUM)
        put(wp, r, 8, row["coef"], PCT, True)
        put(wp, r, 9, f"=H{r}*G{r}", NUM)
    r1 = r0 + max(len(res.premium["rows"]), 1) - 1
    rt = r1 + 1
    put(wp, rt, 1, "TOTAL", b=True, fill=TF)
    for col in (2, 3, 4, 5, 6, 7, 9):
        put(wp, rt, col, f"=SUM({CL(col)}{r0}:{CL(col)}{r1})", NUM, b=True, fill=TF)
    S2 = f"'Premium Method'!I{rt}"
    wp.column_dimensions["A"].width = 26
    for col in range(2, 10):
        wp.column_dimensions[CL(col)].width = 18

    # --- Claims
    wc = sheet("Claims Method")
    lab = claims_labels(company, inp)
    wc["A1"], wc["A1"].font = "Claims method - Article 141 (second)", Font(bold=True, size=13)
    wc["A2"] = f"Coefficient set: {SET_LABELS[settings.active_set]}"
    wc["A3"] = ("Periods: " + "; ".join(f"Y{k + 1} = {lab[k]}" for k in range(3))
                + ("  (confirmed by user)" if inp.claims_confirmed else "  (NOT YET CONFIRMED - DRAFT)"))
    hdr(wc, 5, ["Line of business"] + [f"Gross claims paid Y{k + 1}" for k in range(3)]
        + [f"RI claims recovered Y{k + 1}" for k in range(3)]
        + ["Average gross (A)", "Average RI (B)", "Net claims (A - B)", "50% of (A)",
           "RI deducted = MIN(B, 50% A)", "Adjusted net claims", "Coefficient",
           "Required solvency"])
    for k, row in enumerate(res.claims["rows"]):
        r = r0 + k
        put(wc, r, 1, row["name"])
        for y in range(3):
            put(wc, r, 2 + y, row["gc"][y], NUM, True)
            put(wc, r, 5 + y, row["rc"][y], NUM, True)
        put(wc, r, 8, f"=AVERAGE(B{r}:D{r})", NUM)
        put(wc, r, 9, f"=AVERAGE(E{r}:G{r})", NUM)
        put(wc, r, 10, f"=H{r}-I{r}", NUM)
        put(wc, r, 11, f"=H{r}*{RI_CAP}", NUM)
        put(wc, r, 12, f"=MIN(I{r},K{r})", NUM)
        put(wc, r, 13, f"=H{r}-L{r}", NUM)
        put(wc, r, 14, row["coef"], PCT, True)
        put(wc, r, 15, f"=N{r}*M{r}", NUM)
    c1 = r0 + max(len(res.claims["rows"]), 1) - 1
    ct = c1 + 1
    put(wc, ct, 1, "TOTAL", b=True, fill=TF)
    for col in list(range(2, 14)) + [15]:
        put(wc, ct, col, f"=SUM({CL(col)}{r0}:{CL(col)}{c1})", NUM, b=True, fill=TF)
    S3 = f"'Claims Method'!O{ct}"
    wc.column_dimensions["A"].width = 26
    for col in range(2, 16):
        wc.column_dimensions[CL(col)].width = 16

    # --- Net assets and liabilities
    wa = sheet("Net Assets and Liabilities")
    wa["A1"], wa["A1"].font = "Net assets and liabilities (Equity and A&L)", Font(bold=True, size=13)
    hdr(wa, 3, ["Asset / liability class", "Ref", "Amount (KWD)"])
    r = 4
    arow = {}
    for k, name, ref in ASSET_ITEMS:
        put(wa, r, 1, name), put(wa, r, 2, ref), put(wa, r, 3, _f(inp.assets[k]), NUM, True)
        arow[ref] = r
        r += 1
    put(wa, r, 1, "Total assets", b=True, fill=TF), put(wa, r, 2, "A = A1+...+A6")
    put(wa, r, 3, f"=SUM(C4:C{r - 1})", NUM, b=True, fill=TF)
    TA = r
    r += 1
    l0 = r
    lrow = {}
    for k, name, ref in LIAB_ITEMS:
        put(wa, r, 1, name), put(wa, r, 2, ref), put(wa, r, 3, _f(inp.liabilities[k]), NUM, True)
        lrow[ref] = r
        r += 1
    put(wa, r, 1, "Total liabilities", b=True, fill=TF), put(wa, r, 2, "L = L1+L2+L3")
    put(wa, r, 3, f"=SUM(C{l0}:C{r - 1})", NUM, b=True, fill=TF)
    TL = r
    r += 1
    put(wa, r, 1, "Net assets / (liability)", b=True, fill=LF), put(wa, r, 2, "X = A - L")
    put(wa, r, 3, f"=C{TA}-C{TL}", NUM, b=True, fill=LF)
    XN = r
    r += 2
    put(wa, r, 1, "Non-real assets (information)", b=True)
    r += 1
    n0 = r
    for n, a_ in inp.non_real:
        if n or a_:
            put(wa, r, 1, n), put(wa, r, 3, _f(a_), NUM, True)
            r += 1
    put(wa, r, 1, "Total non-real assets")
    put(wa, r, 3, f"=SUM(C{n0}:C{r - 1})" if r > n0 else 0, NUM)
    NR = r
    r += 1
    put(wa, r, 1, "Net assets used for solvency (X)", b=True, fill=LF)
    put(wa, r, 2, "non-real assets deducted" if settings.deduct_non_real else "no deduction (template)")
    put(wa, r, 3, f"=C{XN}-C{NR}" if settings.deduct_non_real else f"=C{XN}", NUM, b=True, fill=LF)
    XU = r
    wa.column_dimensions["A"].width = 38
    wa.column_dimensions["B"].width = 26
    wa.column_dimensions["C"].width = 18
    NA = "'Net Assets and Liabilities'!"

    # --- IFRS 17
    wi = sheet("IFRS 17 Breakup")
    wi["A1"], wi["A1"].font = "IFRS 17 breakup (template sign conventions)", Font(bold=True, size=13)
    r = 3
    totals = {}
    for b, (title, items) in IFRS_BLOCKS.items():
        hdr(wi, r, [title, "Formula sign", "Amount (KWD)"])
        r += 1
        expr = []
        for k, labl, sign, hint in items:
            put(wi, r, 1, labl)
            put(wi, r, 2, "+" if sign > 0 else "-")
            put(wi, r, 3, _f(inp.ifrs[b][k]), NUM, True)
            if hint:
                put(wi, r, 4, hint)
            expr.append(f"{'+' if sign > 0 else '-'}C{r}")
            r += 1
        put(wi, r, 1, title.split(" - ")[0], b=True, fill=TF)
        put(wi, r, 3, "=" + "".join(expr).lstrip("+"), NUM, b=True, fill=TF)
        totals[b] = f"C{r}"
        r += 2
    put(wi, r, 1, "Net insurance contract liabilities (gross LRC + LIC)", b=True)
    put(wi, r, 3, f"={totals['g_lrc']}+{totals['g_lic']}", NUM, b=True)
    ni = r
    r += 1
    put(wi, r, 1, "Net reinsurance contract assets (RI LRC + LIC)", b=True)
    put(wi, r, 3, f"={totals['r_lrc']}+{totals['r_lic']}", NUM, b=True)
    nrw = r
    r += 1
    put(wi, r, 1, "Equity and A&L: L1 + L2 - A1 - A2")
    put(wi, r, 3, f"={NA}C{lrow['L1']}+{NA}C{lrow['L2']}-{NA}C{arow['A1']}-{NA}C{arow['A2']}", NUM)
    lg = r
    r += 1
    put(wi, r, 1, "Difference"), put(wi, r, 3, f"=C{ni}+C{nrw}-C{lg}", NUM)
    r += 1
    put(wi, r, 1, "Check", b=True)
    put(wi, r, 3, f'=IF(ABS(C{r - 1})<={TOL},"RECONCILED","DIFFERENCE")', b=True)
    wi.column_dimensions["A"].width = 50
    wi.column_dimensions["B"].width = 12
    wi.column_dimensions["C"].width = 18
    wi.column_dimensions["D"].width = 52

    # --- Solvency
    wsv = sheet("Solvency")
    wsv["A1"], wsv["A1"].font = "Solvency assessment", Font(bold=True, size=13)
    wsv["A2"] = f"Coefficient set: {SET_LABELS[settings.active_set]}  |  {res.compliance['text']}"
    hdr(wsv, 4, ["Item", "Ref", "Amount (KWD)"])
    life_ref = "0"
    if res.life["enabled"]:
        base = 26
        hdr(wsv, base, ["Life requirement", "Gross", "RI", "50% of gross", "RI deducted", "Net",
                        "Coef.", "Required"])
        for k, row in enumerate(res.life["rows"]):
            rr = base + 1 + k
            put(wsv, rr, 1, row["name"])
            put(wsv, rr, 2, row["gross"], NUM, True)
            put(wsv, rr, 3, row["ri"], NUM, True)
            put(wsv, rr, 4, f"=B{rr}*{RI_CAP}", NUM)
            put(wsv, rr, 5, f"=MIN(D{rr},C{rr})", NUM)
            put(wsv, rr, 6, f"=B{rr}-E{rr}", NUM)
            put(wsv, rr, 7, row["coef"], PCT, True)
            put(wsv, rr, 8, f"=F{rr}*G{rr}", NUM)
        life_ref = f"SUM(H{base + 1}:H{base + 3})"
    lines = [
        ("Net assets / (liability) as per IFRS 17", "(X)", f"={NA}C{XU}"),
        ("Minimum capital required - premium method", "(S2)", f"={S2}"),
        ("Minimum capital required - claims method", "(S3)", f"={S3}"),
        ("Minimum required capital for non-life", "(Y) = max(S2, S3)", "=MAX(C6,C7)"),
        ("Required capital for life", "(S4)", f"={life_ref}"),
        ("Investment risk (market risk)", "(IR)", _f(inp.investment_risk)),
        ("Minimum required risk capital", "Z = Y + S4 + IR", "=C8+C9+C10"),
        *([("Minimum capital requirement", "(S1)", _f(inp.s1))] if USE_S1 else []),
        ("BCAR capital requirement", "(BCAR)", _f(inp.bcar)),
        ("Additional capital requirement", ADD_MODES[settings.additional_mode],
         _f(inp.additional_capital)),
    ]
    k1 = 1 if USE_S1 else 0                      # S1 row present?  (shifts the rows below it)
    c_bcar, c_add, r_s = f"C{12 + k1}", f"C{13 + k1}", 14 + k1
    terms = ("C12," if USE_S1 else "") + f"{c_bcar},C11"
    s_formula = {"add_to_s": f"=MAX({terms})+{c_add}",
                 "add_to_z": "=MAX(" + ("C12," if USE_S1 else "") + f"{c_bcar},C11+{c_add})",
                 "memo": f"=MAX({terms})"}[settings.additional_mode]
    s_label = "S = max(S1, BCAR, Z) [+ additional]" if USE_S1 else "S = max(BCAR, Z) [+ additional]"
    lines += [("Total minimum required capital", s_label, s_formula),
              ("Surplus / (deficit)", "(X - S)", f"=C5-C{r_s}"),
              ("Solvency ratio", "(X) / (S)", f'=IF(C{r_s}>0,C5/C{r_s},"n/a")')]
    for k, (a_, b_, v) in enumerate(lines):
        rr = 5 + k
        put(wsv, rr, 1, a_, b=rr in (8, 11, r_s, r_s + 2))
        put(wsv, rr, 2, b_)
        put(wsv, rr, 3, v, PCT if rr == r_s + 2 else NUM, inp_=isinstance(v, float),
                b=rr in (8, 11, r_s, r_s + 2))
    wsv.column_dimensions["A"].width = 44
    wsv.column_dimensions["B"].width = 40
    for col in range(3, 9):
        wsv.column_dimensions[CL(col)].width = 17
    wsv["A20"] = "Article 144 status"
    wsv["A20"].font = bold
    wsv["B20"] = res.art144["title"]
    wsv["A21"] = "Binding component"
    wsv["B21"] = res.capital["binding"]

    # --- Coefficients + notes via the report model
    if SHOW_DISCREPANCIES:
        model = build_coef_report(company, inp, settings, res, coef_sets)
        wk = sheet("Coefficient Comparison")
        wk["A1"], wk["A1"].font = "Template vs Article 141 coefficients", Font(bold=True, size=13)
    else:
        model = ReportModel("", "", [], [build_coef_applied_section(
            inp, settings, coef_sets, "Coefficients applied")], [])
        wk = sheet("Coefficients Applied")
        wk["A1"], wk["A1"].font = "Coefficients applied", Font(bold=True, size=13)
    t = model.sections[0].tables[0]
    hdr(wk, 3, t.header)
    for k, row in enumerate(t.rows):
        for j, v in enumerate(row):
            put(wk, 4 + k, 1 + j, v)
            if "DISCREPANCY" in str(v):
                wk.cell(4 + k, 1 + j).fill = PatternFill("solid", fgColor="FFE9B3")
    for col, w in zip("ABCDEFG", (24, 10, 11, 12, 10, 34, 62)):
        wk.column_dimensions[col].width = w
    wn = sheet("Notes and Findings")
    wn["A1"], wn["A1"].font = "Validation findings and template observations", Font(bold=True, size=13)
    r = 3
    hdr(wn, r, ["Level", "Area", "Message"])
    for i in res.issues:
        r += 1
        put(wn, r, 1, i["level"].upper()), put(wn, r, 2, i["area"]), put(wn, r, 3, i["msg"])
    r += 2
    put(wn, r, 1, "Template observations", b=True)
    for t_ in TEMPLATE_NOTES:
        r += 1
        put(wn, r, 1, t_)
    wn.column_dimensions["A"].width = 12
    wn.column_dimensions["B"].width = 16
    wn.column_dimensions["C"].width = 120

    # --- Summary sheet first
    ws = wb.create_sheet("Summary", 0)
    ws.sheet_view.showGridLines = False
    ws["A1"], ws["A1"].font = "Solvency margin report", Font(bold=True, size=15)
    meta = [("Company", company.company_name), ("Head office", company.head_office_name),
            ("Branch", company.branch_name), ("Country of head office", company.head_office_country),
            ("Country of branch", company.branch_country),
            ("Regulatory authority", company.regulator),
            ("Reporting period", f"{company.reporting_period} ({company.period_type})"),
            ("Reporting date", company.reporting_date), ("Financial year", company.financial_year),
            ("Currency", company.currency), ("Coefficient set used", SET_LABELS[settings.active_set]),
            ("Coefficient status", res.compliance["text"]),
            ("Claims periods", "Confirmed by user" if inp.claims_confirmed else
             "NOT CONFIRMED - DRAFT"),
            ("Prepared by", company.prepared_by), ("Reviewed by", company.reviewed_by),
            ("Approved by", company.approved_by)]
    for k, (a_, b_) in enumerate(meta):
        put(ws, 3 + k, 1, a_, b=True)
        put(ws, 3 + k, 2, b_)
    r = 3 + len(meta) + 1
    hdr(ws, r, ["Key figure", "Amount (KWD)"])
    for k, (lbl, ref, f_) in enumerate([
            ("Total assets", f"={NA}C{TA}", NUM), ("Total liabilities", f"={NA}C{TL}", NUM),
            ("Net assets (X)", "=Solvency!C5", NUM), ("Premium method (S2)", "=Solvency!C6", NUM),
            ("Claims method (S3)", "=Solvency!C7", NUM), ("Higher of the two (Y)", "=Solvency!C8", NUM),
            ("Investment risk", "=Solvency!C10", NUM), ("Additional capital", f"=Solvency!{c_add}", NUM),
            ("Total minimum required capital (S)", f"=Solvency!C{r_s}", NUM),
            ("Surplus / (deficit)", f"=Solvency!C{r_s + 1}", NUM),
            ("Solvency ratio", f"=Solvency!C{r_s + 2}", PCT)]):
        put(ws, r + 1 + k, 1, lbl, b=k in (8, 10))
        put(ws, r + 1 + k, 2, ref, f_, b=k in (8, 10))
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 70
    if "Sheet" in wb.sheetnames and wb["Sheet"].max_row == 1 and wb["Sheet"]["A1"].value is None:
        del wb["Sheet"]                     # unused default sheet
    wb.save(path)


# ---- Word -----------------------------------------------------------------------------------
def export_word(path: str, model: ReportModel) -> None:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Cm(1.6))
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(10)

    def shade(cell, hex_):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), hex_)
        tcPr.append(shd)

    def table(header, rows, align, total=False):
        t = doc.add_table(rows=1, cols=len(header))
        t.style = "Table Grid"
        for j, h in enumerate(header):
            c = t.rows[0].cells[j]
            c.text = ""
            run = c.paragraphs[0].add_run(str(h))
            run.bold, run.font.size = True, Pt(8.5)
            shade(c, "CFE0F7")
        for k, row in enumerate(rows):
            cells = t.add_row().cells
            last = total and k == len(rows) - 1
            for j, v in enumerate(row):
                cells[j].text = ""
                p = cells[j].paragraphs[0]
                run = p.add_run(str(v))
                run.font.size = Pt(8.5)
                run.bold = last
                if align[j] == "r":
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                if last:
                    shade(cells[j], "E6F6EE")
        doc.add_paragraph()

    h = doc.add_heading(model.title, 0)
    for r in h.runs:
        r.font.color.rgb = RGBColor(0x2F, 0x3B, 0x52)
    if model.subtitle:
        doc.add_paragraph(model.subtitle)
    if model.meta:
        t = doc.add_table(rows=0, cols=2)
        t.style = "Table Grid"
        for k, v in model.meta:
            cells = t.add_row().cells
            cells[0].text, cells[1].text = str(k), str(v)
            cells[0].paragraphs[0].runs[0].bold = True
            shade(cells[0], "EDE7F8")
        doc.add_paragraph()
    for s in model.sections:
        doc.add_heading(s.heading, 1)
        for ptxt in s.paras:
            p = doc.add_paragraph(ptxt)
            if ptxt.startswith(("DRAFT", "WARNING")):
                for r in p.runs:
                    r.bold, r.font.color.rgb = True, RGBColor(0xC0, 0x50, 0x4D)
        for t in s.tables:
            doc.add_paragraph(t.title).runs[0].bold = True
            n = len(t.header)
            align = t.align or (["l"] + ["r"] * (n - 1))
            table(t.header, t.rows, align, t.total_row)
        if s.image and os.path.exists(s.image):
            doc.add_picture(s.image, width=Cm(23))
    if model.signoff:
        doc.add_heading("Sign-off", 1)
        table(["Role", "Name", "Signature", "Date"], model.signoff, ["l"] * 4)
    doc.save(path)


# ---- PDF ------------------------------------------------------------------------------------
def _pdf_font() -> tuple:
    """Register a Unicode TrueType font when one is available, else use Helvetica."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    cands = [("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
             ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
             ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf"),
             ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]
    for reg, bold in cands:
        if os.path.exists(reg) and os.path.exists(bold):
            try:
                pdfmetrics.registerFont(TTFont("SolvReg", reg))
                pdfmetrics.registerFont(TTFont("SolvBold", bold))
                return "SolvReg", "SolvBold"
            except Exception:
                continue
    return "Helvetica", "Helvetica-Bold"


def export_pdf(path: str, model: ReportModel) -> None:
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer,
                                    Table, TableStyle)
    reg, bold = _pdf_font()
    ink = colors.HexColor(PASTEL["text"])
    H1 = ParagraphStyle("H1", fontName=bold, fontSize=15, textColor=ink, spaceAfter=6)
    H2 = ParagraphStyle("H2", fontName=bold, fontSize=11.5, textColor=colors.HexColor(PASTEL["blue_d"]),
                        spaceBefore=10, spaceAfter=4)
    H3 = ParagraphStyle("H3", fontName=bold, fontSize=9, textColor=ink, spaceBefore=6, spaceAfter=3)
    B = ParagraphStyle("B", fontName=reg, fontSize=8.5, leading=11, textColor=ink, spaceAfter=3)
    WARN = ParagraphStyle("W", parent=B, fontName=bold, textColor=colors.HexColor(PASTEL["red_d"]))
    CL = ParagraphStyle("CL", fontName=reg, fontSize=7.5, leading=9, textColor=ink)
    CR = ParagraphStyle("CR", parent=CL, alignment=2)
    CH = ParagraphStyle("CH", fontName=bold, fontSize=7.5, leading=9, textColor=ink, alignment=1)
    doc = SimpleDocTemplate(path, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=14 * mm, title=model.title)
    width = landscape(A4)[0] - 24 * mm
    story = [Paragraph(escape(model.title), H1)]
    if model.subtitle:
        story.append(Paragraph(escape(model.subtitle), B))

    def tbl(header, rows, align, total=False, first_w=None):
        n = len(header)
        data = [[Paragraph(escape(str(h)), CH) for h in header]]
        for k, row in enumerate(rows):
            data.append([Paragraph(("<b>%s</b>" if total and k == len(rows) - 1 else "%s")
                                   % escape(str(v)), CR if align[j] == "r" else CL)
                         for j, v in enumerate(row)])
        longest = [max([len(str(header[j]))] + [len(str(r[j])) for r in rows]) for j in range(n)]
        wts = [min(max(x, 8), 60) for x in longest]
        tot = sum(wts)
        widths = [width * w / tot for w in wts]
        t = Table(data, colWidths=widths, repeatRows=1)
        style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#CFE0F7")),
                 ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor(PASTEL["line"])),
                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                 ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F9FC")])]
        if total:
            style.append(("BACKGROUND", (0, len(data) - 1), (-1, len(data) - 1),
                          colors.HexColor("#E6F6EE")))
        t.setStyle(TableStyle(style))
        return t

    if model.meta:
        half = (len(model.meta) + 1) // 2
        pairs = []
        for k in range(half):
            row = []
            for item in (model.meta[k], model.meta[k + half] if k + half < len(model.meta)
                         else ("", "")):
                row += [Paragraph("<b>%s</b>" % escape(str(item[0])), CL),
                        Paragraph(escape(str(item[1])), CL)]
            pairs.append(row)
        t = Table(pairs, colWidths=[width * 0.14, width * 0.36, width * 0.14, width * 0.36])
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor(PASTEL["line"])),
                               ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EDE7F8")),
                               ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#EDE7F8"))]))
        story += [t, Spacer(1, 6)]
    for s in model.sections:
        story.append(Paragraph(escape(s.heading), H2))
        for ptxt in s.paras:
            story.append(Paragraph(escape(ptxt), WARN if ptxt.startswith(("DRAFT", "WARNING")) else B))
        for t in s.tables:
            n = len(t.header)
            align = t.align or (["l"] + ["r"] * (n - 1))
            if len(t.rows) < 24:
                story.append(KeepTogether([Paragraph(escape(t.title), H3),
                                           tbl(t.header, t.rows, align, t.total_row)]))
            else:
                story.append(Paragraph(escape(t.title), H3))
                story.append(tbl(t.header, t.rows, align, t.total_row))
            story.append(Spacer(1, 4))
        if s.image and os.path.exists(s.image):
            story.append(Image(s.image, width=width * 0.9, height=width * 0.9 * 3.9 / 11.5))
    if model.signoff:
        story.append(Paragraph("Sign-off", H2))
        rows = [[r[0], r[1], "", ""] for r in model.signoff]
        t = tbl(["Role", "Name", "Signature", "Date"], rows, ["l"] * 4)
        story.append(t)

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont(reg, 7)
        canvas.setFillColor(ink)
        canvas.drawString(12 * mm, 7 * mm, f"{APP_NAME} v{APP_VERSION}")
        canvas.drawRightString(landscape(A4)[0] - 12 * mm, 7 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)


# =====================================================================================
# 7. PyQt6 INTERFACE - styling, shared widgets, application context
# =====================================================================================
def build_style() -> str:
    P = PASTEL
    return f"""
* {{ font-family: 'Segoe UI','Inter','Helvetica Neue',Arial,sans-serif; font-size: 10pt;
     color: {P['text']}; }}
QMainWindow, QWidget#Root {{ background: {P['grey']}; }}
QScrollArea {{ border: none; background: transparent; }}
QWidget#PageBody {{ background: transparent; }}
QFrame#Sidebar {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #DCE9FA,
     stop:0.55 #E6E3F8, stop:1 #E1F4EA); border-right: 1px solid {P['line']}; }}
QFrame#TopBar {{ background: white; border-bottom: 1px solid {P['line']}; }}
QLabel#Logo {{ font-size: 15pt; font-weight: 700; color: #3B5FA8; }}
QLabel#LogoSub {{ color: #6B7A99; font-size: 8.5pt; }}
QPushButton#Nav {{ text-align: left; padding: 10px 14px; border: none; border-radius: 12px;
     background: transparent; font-size: 10.5pt; font-weight: 500; }}
QPushButton#Nav:hover {{ background: rgba(255,255,255,0.7); }}
QPushButton#Nav:checked {{ background: white; color: #3B5FA8; font-weight: 700; }}
QPushButton {{ border-radius: 10px; padding: 8px 16px; background: {P['blue']};
     border: 1px solid #8FB5E6; color: #1F2D4A; font-weight: 600; }}
QPushButton:hover {{ background: #97BCEB; }}
QPushButton:disabled {{ background: #E8ECF3; color: #9AA5BB; border-color: #E0E5EF; }}
QPushButton[kind="mint"] {{ background: {P['mint']}; border-color: #8FD6B5; }}
QPushButton[kind="mint"]:hover {{ background: #A3E3C6; }}
QPushButton[kind="lav"] {{ background: {P['lav']}; border-color: #BFAEE6; }}
QPushButton[kind="lav"]:hover {{ background: #CDBDEB; }}
QPushButton[kind="ghost"] {{ background: white; border: 1px solid {P['line']}; font-weight: 500; }}
QPushButton[kind="ghost"]:hover {{ background: #F3F6FB; }}
QPushButton[kind="danger"] {{ background: {P['red']}; border-color: #E79E9E; }}
QFrame#Card {{ background: white; border: 1px solid #E2E8F2; border-radius: 14px; }}
QLabel#PageTitle {{ font-size: 19pt; font-weight: 700; }}
QLabel#PageSub {{ color: #6B7A99; }}
QLabel#Section {{ font-size: 11.5pt; font-weight: 700; }}
QLabel#KpiTitle {{ color: #6B7A99; font-size: 9pt; font-weight: 600; }}
QLabel#KpiValue {{ font-size: 16pt; font-weight: 700; }}
QLabel#KpiSub {{ color: #8793AD; font-size: 8.5pt; }}
QLabel#Chip {{ background: {P['lav']}; border-radius: 10px; padding: 3px 10px;
     font-weight: 600; font-size: 9pt; }}
QLineEdit, QDoubleSpinBox, QComboBox, QDateEdit, QPlainTextEdit {{ background: white;
     border: 1px solid {P['line']}; border-radius: 8px; padding: 6px 8px;
     selection-background-color: {P['blue']}; }}
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus, QDateEdit:focus
     {{ border: 1px solid #7FA6E0; }}
QLineEdit:read-only {{ background: #F3F5FA; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px;
     border: 1px solid #A9B6CE; background: white; }}
QCheckBox::indicator:checked {{ background: {P['mint_d']}; border-color: {P['mint_d']}; }}
QGroupBox {{ background: white; border: 1px solid #E2E8F2; border-radius: 14px;
     margin-top: 14px; padding: 16px 12px 10px 12px; font-weight: 700; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 16px; padding: 0 6px; }}
QTableWidget {{ background: white; alternate-background-color: #F8F6FD;
     gridline-color: #E8ECF4; border: 1px solid #E2E8F2; border-radius: 10px;
     selection-background-color: #DCE9FA; selection-color: #1F2D4A; }}
QHeaderView::section {{ background: #DCE9FA; padding: 6px 6px; border: none;
     border-right: 1px solid white; font-weight: 700; font-size: 9pt; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: #E9EDF5; padding: 8px 18px; margin-right: 4px;
     border-top-left-radius: 10px; border-top-right-radius: 10px; }}
QTabBar::tab:selected {{ background: white; font-weight: 700; color: #3B5FA8; }}
QListWidget {{ background: white; border: 1px solid #E2E8F2; border-radius: 10px; padding: 4px; }}
QListWidget::item {{ padding: 6px 8px; border-radius: 6px; }}
QToolTip {{ background: #2F3B52; color: white; border: none; padding: 6px; }}
QScrollBar:vertical {{ width: 10px; background: transparent; }}
QScrollBar::handle:vertical {{ background: #C8D2E6; border-radius: 5px; min-height: 30px; }}
QScrollBar:horizontal {{ height: 10px; background: transparent; }}
QScrollBar::handle:horizontal {{ background: #C8D2E6; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
"""


TONES = {  # level -> (background, text)
    "ok": ("#DDF5EA", "#1F6B4F"), "warn": ("#FFF3D6", "#8A5A00"),
    "error": ("#FBE0E0", "#9B2C2C"), "info": ("#E4EEFB", "#2F4C85"),
}
ACCENT = {"blue": PASTEL["blue_d"], "mint": PASTEL["mint_d"], "lav": PASTEL["lav_d"],
          "peach": "#E0925B", "red": PASTEL["red_d"], "grey": "#9AA5BB"}


def shadow(w: QWidget, blur: int = 18) -> None:
    eff = QGraphicsDropShadowEffect(w)
    eff.setBlurRadius(blur)
    eff.setOffset(0, 2)
    eff.setColor(QColor(60, 80, 130, 38))
    w.setGraphicsEffect(eff)


def button(text: str, kind: str = "", tip: str = "") -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setProperty("kind", kind)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def card(layout=None) -> QFrame:
    f = QFrame()
    f.setObjectName("Card")
    shadow(f)
    if layout is not None:
        f.setLayout(layout)
    return f


def section_label(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("Section")
    return lab


class Banner(QLabel):
    def __init__(self, text: str = "", level: str = "info"):
        super().__init__(text)
        self.setWordWrap(True)
        self.set(text, level)

    def set(self, text: str, level: str = "info") -> None:
        bg, fg = TONES[level]
        self.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:10px; padding:9px 14px;"
                           "font-weight:600;")
        self.setText(text)
        self.setVisible(bool(text))


class KpiCard(QFrame):
    def __init__(self, title: str, icon: str, tone: str = "blue"):
        super().__init__()
        self.setObjectName("Card")
        shadow(self)
        self._tone = tone
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(2)
        top = QHBoxLayout()
        ic = QLabel(icon)
        ic.setStyleSheet("font-size:14pt;")
        t = QLabel(title)
        t.setObjectName("KpiTitle")
        t.setWordWrap(True)
        top.addWidget(ic)
        top.addWidget(t, 1)
        v.addLayout(top)
        self.value = QLabel("-")
        self.value.setObjectName("KpiValue")
        self.sub = QLabel("")
        self.sub.setObjectName("KpiSub")
        self.sub.setWordWrap(True)
        v.addWidget(self.value)
        v.addWidget(self.sub)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        self.setStyleSheet(f"QFrame#Card {{ border-left: 5px solid {ACCENT[tone]}; }}")

    def set(self, value: str, sub: str = "", tone: Optional[str] = None,
            negative: bool = False) -> None:
        self.value.setText(value)
        self.value.setStyleSheet(f"color:{PASTEL['red_d']};" if negative else "")
        self.sub.setText(sub)
        if tone:
            self.set_tone(tone)


class ChartCanvas(FigureCanvasQTAgg):
    def __init__(self, draw_fn, height: int = 300):
        self.fig = Figure(figsize=(5, 3), dpi=100, facecolor="white")
        super().__init__(self.fig)
        self.draw_fn = draw_fn
        self.setMinimumHeight(height)

    def update_chart(self, res: Result) -> None:
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        self.draw_fn(ax, res)
        self.fig.tight_layout()
        self.draw_idle()


class Toast(QLabel):
    """Pop-up notification in the bottom-right corner (success / error / warning / info)."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setWordWrap(True)
        self.setMaximumWidth(460)
        self.hide()
        self._fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._fx)
        self._anim = QPropertyAnimation(self._fx, b"opacity", self)
        self._anim.setDuration(350)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade)
        self._anim.finished.connect(self._done)
        self._fading = False

    def show_msg(self, level: str, text: str) -> None:
        bg, fg = TONES.get(level, TONES["info"])
        icon = {"ok": "\u2714", "warn": "\u26a0", "error": "\u2716", "info": "\u2139"}[level]
        self.setStyleSheet(f"background:{bg}; color:{fg}; border:1px solid {fg}; "
                           "border-radius:12px; padding:12px 16px; font-weight:600;")
        self.setText(f"{icon}  {text}")
        self.adjustSize()
        self.place()
        self._fading = False
        self._anim.stop()
        self._fx.setOpacity(1.0)
        self.show()
        self.raise_()
        self._timer.start(7000 if level == "error" else 4000)

    def place(self) -> None:
        p = self.parentWidget()
        if p:
            self.move(p.width() - self.width() - 24, p.height() - self.height() - 24)

    def _fade(self) -> None:
        self._fading = True
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.start()

    def _done(self) -> None:
        if self._fading:
            self.hide()


class Grid(QTableWidget):
    """Table with typed columns: label | text | input | calc | pct | pct_input.
    Supports Excel-style paste (Ctrl+V) and Delete."""
    edited = pyqtSignal(int, int, object)
    invalid = pyqtSignal(str)
    EDIT = ("text", "input", "pct_input")

    def __init__(self, headers: list, kinds: list, rows: int, stretch: bool = True,
                 min_col: int = 100, first_col: int = 0):
        super().__init__(rows, len(headers))
        self.kinds = list(kinds)
        self._busy = False
        self._raw: dict = {}
        self.setHorizontalHeaderLabels(headers)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(32)
        self.setAlternatingRowColors(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setWordWrap(True)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        hh = self.horizontalHeader()
        hh.setMinimumSectionSize(min_col)
        hh.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        hh.setSectionResizeMode(QHeaderView.ResizeMode.Stretch if stretch
                                else QHeaderView.ResizeMode.Interactive)
        if first_col:
            hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
            self.setColumnWidth(0, first_col)
        elif stretch:
            hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._busy = True
        for r in range(rows):
            for c in range(len(headers)):
                self._make_item(r, c)
        self._busy = False
        self.itemChanged.connect(self._on_item)

    def _make_item(self, r: int, c: int) -> QTableWidgetItem:
        it = QTableWidgetItem("")
        k = self.kinds[c]
        al = Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignLeft if k in ("label", "text")
                                              else Qt.AlignmentFlag.AlignRight)
        it.setTextAlignment(al)
        flags = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
        if k in self.EDIT:
            flags |= Qt.ItemFlag.ItemIsEditable
        it.setFlags(flags)
        if k in ("calc", "pct"):
            it.setBackground(QColor("#F4F1FB"))
        self.setItem(r, c, it)
        return it

    def make_editable(self, r: int, c: int, yes: bool) -> None:
        it = self.item(r, c)
        f = it.flags()
        nf = f | Qt.ItemFlag.ItemIsEditable if yes else f & ~Qt.ItemFlag.ItemIsEditable
        if nf != f:
            self._busy = True
            it.setFlags(nf)
            self._busy = False

    def put(self, r: int, c: int, v) -> None:
        k = self.kinds[c]
        it = self.item(r, c)
        self._busy = True
        try:
            if k in ("label", "text"):
                it.setText("" if v is None else str(v))
            elif isinstance(v, str) and k in ("calc", "pct"):
                it.setText(v)
                self._raw[(r, c)] = None
            elif v is None or v == "":
                it.setText("")
                self._raw[(r, c)] = None
            elif k in ("pct", "pct_input"):
                it.setText(fmt_pct(v, 1))
                self._raw[(r, c)] = float(v)
            else:
                it.setText(fmt(v))
                self._raw[(r, c)] = float(v)
                it.setForeground(QColor(PASTEL["red_d"] if float(v) < -TOL else PASTEL["text"]))
        finally:
            self._busy = False

    def raw(self, r: int, c: int):
        return self._raw.get((r, c))

    def style_row(self, r: int, kind: str) -> None:
        colors = {"section": "#DCE9FA", "total": "#E6F6EE", "grand": "#E9E1F7", "plain": ""}
        self._busy = True
        for c in range(self.columnCount()):
            it = self.item(r, c)
            f = it.font()
            f.setBold(kind != "plain")
            it.setFont(f)
            if kind != "plain":
                it.setBackground(QColor(colors[kind]))
        self._busy = False

    def tint(self, r: int, c: int, color: Optional[str], tip: str = "") -> None:
        it = self.item(r, c)
        self._busy = True
        if color:
            it.setBackground(QColor(color))
        else:
            it.setBackground(QColor("#F4F1FB") if self.kinds[c] in ("calc", "pct")
                             else QColor("white") if self.kinds[c] in self.EDIT
                             else QColor(0, 0, 0, 0))
        it.setToolTip(tip)
        self._busy = False

    def fit_height(self) -> None:
        h = self.horizontalHeader().height() + 22
        for r in range(self.rowCount()):
            h += self.rowHeight(r)
        self.setMinimumHeight(h)
        self.setMaximumHeight(h + 2)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def _on_item(self, it: QTableWidgetItem) -> None:
        if self._busy:
            return
        r, c = it.row(), it.column()
        k = self.kinds[c]
        if k == "input" or k == "pct_input":
            try:
                txt = it.text().strip()
                v = parse_num(txt)
                if k == "pct_input" and "%" not in txt:
                    v = v / 100.0
            except ValueError:
                self.invalid.emit(f"'{it.text()}' is not a valid number.")
                self.put(r, c, self._raw.get((r, c)) or 0.0)
                return
            self.put(r, c, v)
            self.edited.emit(r, c, v)
        elif k == "text":
            self.edited.emit(r, c, it.text())

    def keyPressEvent(self, e) -> None:
        if e.matches(QKeySequence.StandardKey.Paste):
            self._paste()
            return
        if e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and \
                self.state() != QAbstractItemView.State.EditingState:
            for idx in self.selectedIndexes():
                if self.kinds[idx.column()] == "input" and \
                        self.item(idx.row(), idx.column()).flags() & Qt.ItemFlag.ItemIsEditable:
                    self.item(idx.row(), idx.column()).setText("0")
            return
        super().keyPressEvent(e)

    def _paste(self) -> None:
        text = QApplication.clipboard().text()
        rows = [ln.split("\t") for ln in text.strip("\r\n").splitlines()]
        r0, c0 = max(self.currentRow(), 0), max(self.currentColumn(), 0)
        for i, row in enumerate(rows):
            for j, cell in enumerate(row):
                r, c = r0 + i, c0 + j
                if r < self.rowCount() and c < self.columnCount():
                    it = self.item(r, c)
                    if it.flags() & Qt.ItemFlag.ItemIsEditable:
                        it.setText(cell.strip())


class AppContext(QObject):
    """Holds all application state, recalculates on every change and persists to SQLite."""
    result_changed = pyqtSignal()
    data_loaded = pyqtSignal()
    notify = pyqtSignal(str, str)

    def __init__(self, db: Database):
        super().__init__()
        self.db = db
        self.company = Company()
        self.inp = Inputs()
        self.settings = Settings()
        self.coef_sets = default_coef_sets()
        self.unlocked = False
        self.result: Optional[Result] = None
        self.recent_exports: list = []
        custom = db.load_custom_coefs()
        if custom:
            self.coef_sets[SET_CUSTOM] = custom
        saved = db.get("autosave")
        if saved:
            self.load_payload(saved)
            self.inp = Inputs()          # start every session blank; figures come from an import
        else:
            prof = db.get("company_profile")
            if prof:
                self.company = from_dict(Company, prof)
            if not self.company.reporting_date:
                today = dt.date.today()
                q_end = add_months_end(dt.date(today.year, 3 * ((today.month - 1) // 3) + 1, 1), 2)
                self.company.reporting_date = (q_end if q_end <= today else
                                               add_months_end(q_end, -3)).isoformat()
            self.company.reporting_period = period_label(
                parse_iso(self.company.reporting_date), self.company.period_type)
            self.company.financial_year = self.company.financial_year or str(
                parse_iso(self.company.reporting_date).year)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.autosave)
        self.recalc(save=False)

    # ---- identity / audit
    def user(self) -> str:
        return (self.settings.user_name or os.environ.get("USERNAME")
                or os.environ.get("USER") or "user")

    def audit(self, action, entity="", field_="", old="", new="", detail=""):
        self.db.audit(self.user(), action, entity, field_, old, new, detail)

    def toast(self, level: str, msg: str) -> None:
        self.notify.emit(level, msg)

    # ---- payload
    def payload(self) -> dict:
        return {"company": asdict(self.company), "inputs": asdict(self.inp),
                "settings": asdict(self.settings)}

    def load_payload(self, d: dict) -> None:
        self.company = from_dict(Company, d.get("company"))
        self.inp = from_dict(Inputs, d.get("inputs"))
        keep_user = self.settings.user_name
        self.settings = from_dict(Settings, d.get("settings"))
        if keep_user and not self.settings.user_name:
            self.settings.user_name = keep_user
        if self.settings.active_set not in self.coef_sets:
            self.settings.active_set = SET_TEMPLATE

    def autosave(self) -> None:
        try:
            self.db.set("autosave", self.payload())
        except sqlite3.Error:
            pass

    # ---- recalculation
    def recalc(self, save: bool = True) -> None:
        prev = None
        if parse_iso(self.company.reporting_date):
            snap = self.db.previous_snapshot(self.company.reporting_date)
            prev = snap["ratio"] if snap else None
        self.result = run_all(self.inp, self.settings, self.coef_sets, self.company, prev)
        self.result_changed.emit()
        if save:
            self._timer.start(1500)

    def changed(self) -> None:
        self.recalc()

    def loaded(self) -> None:
        self.recalc()
        self.data_loaded.emit()
        self.result_changed.emit()

    # ---- coefficient administration (PIN protected)
    def unlock(self, parent: QWidget) -> bool:
        if self.unlocked:
            return True
        rec = self.db.get("coef_pin")
        if not rec:
            pin, ok = QInputDialog.getText(
                parent, "Create administrator PIN",
                "No PIN exists yet. Create a PIN (at least 4 characters) to protect "
                "coefficient changes:", QLineEdit.EchoMode.Password)
            if not ok:
                return False
            if len(pin) < 4:
                self.toast("error", "PIN must have at least 4 characters.")
                return False
            pin2, ok = QInputDialog.getText(parent, "Confirm PIN", "Re-enter the PIN:",
                                            QLineEdit.EchoMode.Password)
            if not ok or pin2 != pin:
                self.toast("error", "PINs did not match - no PIN was set.")
                return False
            salt, h = hash_pin(pin)
            self.db.set("coef_pin", {"salt": salt, "hash": h})
            self.audit("pin_created", "coefficients")
            self.unlocked = True
            self.toast("ok", "Administrator PIN created. Coefficient editing unlocked.")
            return True
        pin, ok = QInputDialog.getText(parent, "Authorised users only",
                                       "Enter the coefficient administrator PIN:",
                                       QLineEdit.EchoMode.Password)
        if not ok:
            return False
        if verify_pin(pin, rec["salt"], rec["hash"]):
            self.unlocked = True
            self.audit("coefficients_unlocked", "coefficients")
            self.toast("ok", "Coefficient editing unlocked.")
            return True
        self.audit("coefficients_unlock_failed", "coefficients")
        self.toast("error", "Incorrect PIN.")
        return False


# ---- shared actions ---------------------------------------------------------------------
def run_import(ctx: AppContext, parent: QWidget, sections: set, label: str) -> None:
    path, _ = QFileDialog.getOpenFileName(parent, f"Import {label} from Excel template",
                                          str(Path.home()),
                                          "Excel workbooks (*.xlsx *.xlsm);;All files (*)")
    if not path:
        return
    try:
        rep = read_template_workbook(path)
    except Exception as exc:                      # unreadable / wrong file
        ctx.toast("error", f"Could not read the workbook: {exc}")
        return
    avail = sections & set(rep.sections)
    if not avail:
        ctx.toast("error", "The workbook has none of the expected sheets "
                           "(Premium Non-Life, Claims Non-Life, Equity and A&L, "
                           "IFRS 17 Breakup, Solvency).")
        return
    preview = apply_import(copy.deepcopy(ctx.inp), rep, avail)
    text = "This will REPLACE the current figures for:\n  - " + "\n  - ".join(preview)
    if rep.notes:
        text += "\n\nNotes:\n  - " + "\n  - ".join(rep.notes)
    if rep.warnings:
        text += "\n\nWarnings:\n  - " + "\n  - ".join(rep.warnings[:12])
    box = QMessageBox(parent)
    box.setWindowTitle("Confirm import")
    box.setIcon(QMessageBox.Icon.Question)
    box.setText(f"Import {label} from\n{os.path.basename(path)}?")
    box.setInformativeText(text)
    box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
    if box.exec() != QMessageBox.StandardButton.Yes:
        return
    apply_import(ctx.inp, rep, avail)
    if rep.valuation_date and "premium" in avail and not ctx.company.reporting_date:
        ctx.company.reporting_date = rep.valuation_date.isoformat()
    ctx.audit("import", os.path.basename(path), "sections", "", ",".join(sorted(avail)),
              "; ".join(preview))
    if rep.coefs and (rep.coefs != ctx.coef_sets[SET_TEMPLATE]):
        diff = [f"{ctx.inp.lob_names[i] or 'spare'} ({m})" for m in ("premium", "claims")
                for i in range(N_ROWS)
                if abs(rep.coefs[m][i] - ctx.coef_sets[SET_TEMPLATE][m][i]) > 1e-9]
        if diff:
            ans = QMessageBox.question(
                parent, "Coefficients differ",
                "The workbook's coefficients differ from the built-in template defaults for:\n  - "
                + "\n  - ".join(diff[:12]) + "\n\nLoad them into the CUSTOM coefficient set? "
                "(Requires the administrator PIN. The active set is not changed.)")
            if ans == QMessageBox.StandardButton.Yes and ctx.unlock(parent):
                ctx.coef_sets[SET_CUSTOM] = copy.deepcopy(rep.coefs)
                ctx.db.save_custom_coefs(ctx.coef_sets[SET_CUSTOM])
                ctx.audit("coefficients_imported", "CUSTOM", "all", "", "", os.path.basename(path))
    ctx.loaded()
    ctx.toast("warn" if rep.warnings else "ok",
              f"Imported {label}." + (f" {len(rep.warnings)} warning(s) - review the "
                                      "Solvency Assessment page." if rep.warnings else ""))


def save_current_period(ctx: AppContext, parent: QWidget, silent: bool = False) -> Optional[str]:
    c = ctx.company
    if not parse_iso(c.reporting_date):
        ctx.toast("error", "Set a valid reporting date before saving the period.")
        return None
    name = f"{c.reporting_date}  {c.reporting_period}".strip()
    existing = {p["name"] for p in ctx.db.list_periods()}
    if name in existing and not silent:
        if QMessageBox.question(parent, "Overwrite saved period?",
                                f"'{name}' already exists. Overwrite it?") != \
                QMessageBox.StandardButton.Yes:
            return None
    ctx.db.save_period(name, c.reporting_date, ctx.payload())
    r = ctx.result
    ctx.db.save_snapshot(name, c.reporting_date, ctx.settings.active_set,
                         r.capital["x"], r.capital["s"], r.capital["ratio"])
    ctx.audit("period_saved", name, "solvency_ratio", "", fmt_pct(r.capital["ratio"]))
    ctx.recalc(save=False)
    if not silent:
        ctx.toast("ok", f"Period saved: {name}")
    return name


class Page(QScrollArea):
    def __init__(self, ctx: AppContext, title: str, subtitle: str = ""):
        super().__init__()
        self.ctx = ctx
        self.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("PageBody")
        self.setWidget(body)
        self.v = QVBoxLayout(body)
        self.v.setContentsMargins(28, 22, 28, 28)
        self.v.setSpacing(14)
        head = QHBoxLayout()
        tl = QVBoxLayout()
        tl.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("PageTitle")
        s = QLabel(subtitle)
        s.setObjectName("PageSub")
        s.setWordWrap(True)
        tl.addWidget(t)
        tl.addWidget(s)
        head.addLayout(tl, 1)
        self.head_right = QHBoxLayout()
        self.head_right.setSpacing(8)
        head.addLayout(self.head_right)
        self.v.addLayout(head)

    def load_inputs(self) -> None:
        pass

    def refresh(self) -> None:
        pass

    def finish(self) -> None:
        self.v.addStretch(1)
        self.load_inputs()
        self.refresh()


def spin(lo=-1e12, hi=1e12, dec=3) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setGroupSeparatorShown(True)
    s.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
    s.setAlignment(Qt.AlignmentFlag.AlignRight)
    s.setMinimumWidth(190)
    return s


# ---- 1. Dashboard -----------------------------------------------------------------------
class DashboardPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Dashboard", "Overview of the current solvency position.")
        b1 = button("\u2b07  Import full template", "mint",
                    "Import all sheets from the Kuwait Solvency template (.xlsx / .xlsm)")
        b1.clicked.connect(lambda: run_import(
            ctx, self, {"premium", "claims", "equity", "ifrs", "capital"}, "all sheets"))
        b2 = button("\U0001f4be  Save period", "lav", "Save the current period to the database")
        b2.clicked.connect(lambda: save_current_period(ctx, self))
        self.head_right.addWidget(b1)
        self.head_right.addWidget(b2)
        self.b144 = Banner()
        self.bcoef = Banner()
        self.bissue = Banner()
        for b in (self.b144, self.bcoef, self.bissue):
            self.v.addWidget(b)
        grid = QGridLayout()
        grid.setSpacing(14)
        defs = [("assets", "Total assets", "\U0001f3e6", "blue"),
                ("liab", "Total liabilities", "\U0001f4c4", "lav"),
                ("net", "Net assets / (liability)", "\u2696\ufe0f", "mint"),
                ("prem", "Premium method requirement (S2)", "\U0001f4b0", "blue"),
                ("clm", "Claims method requirement (S3)", "\U0001f4c9", "lav"),
                ("y", "Higher of premium and claims (Y)", "\u2b06\ufe0f", "peach"),
                ("ir", "Investment risk (IR)", "\U0001f4c8", "blue"),
                ("add", "Additional capital requirement", "\u2795", "lav"),
                ("s", "Total minimum required capital (S)", "\U0001f6e1\ufe0f", "peach"),
                ("surplus", "Surplus / (deficit)", "\U0001f4b9", "mint"),
                ("ratio", "Solvency ratio (X / S)", "\U0001f3af", "mint"),
                ("coef", "Coefficient set in use", "\U0001f9ee", "grey")]
        self.k = {}
        for n, (key, title, icon, tone) in enumerate(defs):
            k = KpiCard(title, icon, tone)
            self.k[key] = k
            grid.addWidget(k, n // 4, n % 4)
        self.v.addLayout(grid)
        row = QHBoxLayout()
        row.setSpacing(14)
        self.ch1, self.ch2 = ChartCanvas(draw_lob_chart, 320), ChartCanvas(draw_capital_chart, 320)
        for ch in (self.ch1, self.ch2):
            lay = QVBoxLayout()
            lay.addWidget(ch)
            row.addWidget(card(lay), 1)
        self.v.addLayout(row)
        self.finish()

    def refresh(self) -> None:
        r = self.ctx.result
        c, al = r.capital, r.al
        self.k["assets"].set(fmt(al["total_assets"]), "KWD")
        self.k["liab"].set(fmt(al["total_liabilities"]), "KWD")
        self.k["net"].set(fmt(al["net_assets"]), "Negative net assets" if al["net_assets"] < 0 else
                          ("after non-real assets: " + fmt(al["net_for_solvency"])
                           if al["deducted"] else "KWD"), negative=al["net_assets"] < 0,
                          tone="red" if al["net_assets"] < 0 else "mint")
        self.k["prem"].set(fmt(c["s2"]), "Article 141 - premium method")
        self.k["clm"].set(fmt(c["s3"]), "Article 141 - claims method (3-yr avg)")
        self.k["y"].set(fmt(c["y"]), "Premium method higher" if c["premium_binding"]
                        else "Claims method higher")
        self.k["ir"].set(fmt(c["ir"]), "user-provided")
        self.k["add"].set(fmt(c["additional"]), "user-provided")
        self.k["s"].set(fmt(c["s"]), f"binding: {c['binding']}")
        self.k["surplus"].set(fmt(c["surplus"]), "X - S", negative=c["surplus"] < 0,
                              tone="red" if c["surplus"] < 0 else "mint")
        lvl = r.art144["level"]
        self.k["ratio"].set(fmt_pct(c["ratio"]), r.art144["title"],
                            tone={"ok": "mint", "warn": "peach", "error": "red",
                                  "info": "grey"}[lvl], negative=lvl == "error")
        self.k["coef"].set(SET_LABELS[r.coef_set].split(" (")[0].replace(" coefficients", ""),
                           "NOT confirmed Art.141 compliant" if r.compliance["status"] ==
                           "DISCREPANCY" else ("equals Art.141 mapping" if SHOW_DISCREPANCIES
                                               else "applied to all lines"),
                           tone="peach" if r.compliance["status"] == "DISCREPANCY" else "mint")
        self.b144.set(f"Article 144: {r.art144['title']}. {r.art144['text']}", r.art144["level"])
        self.bcoef.set(r.compliance["text"],
                       "warn" if r.compliance["status"] == "DISCREPANCY" else "info")
        ne = sum(i["level"] == "error" for i in r.issues)
        nw = sum(i["level"] == "warning" for i in r.issues)
        self.bissue.set(f"{ne} error(s) and {nw} warning(s) - see Solvency Assessment for details."
                        if ne or nw else "", "error" if ne else "warn")
        self.ch1.update_chart(r)
        self.ch2.update_chart(r)


# ---- 2. Company information ---------------------------------------------------------------
class CompanyPage(Page):
    FIELDS = [("company_name", "Company name"), ("head_office_name", "Head office name"),
              ("branch_name", "Branch name"), ("head_office_country", "Country of head office"),
              ("branch_country", "Country of branch"), ("regulator", "Regulatory authority")]

    def __init__(self, ctx):
        super().__init__(ctx, "Company Information",
                         "Saved with the period and reusable for subsequent reporting periods.")
        self.edits = {}
        form_box = QGroupBox("Entity and reporting details")
        form = QFormLayout(form_box)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)
        for key, label in self.FIELDS:
            e = QLineEdit()
            e.textEdited.connect(lambda t, k=key: self._set(k, t))
            self.edits[key] = e
            form.addRow(label, e)
        self.ptype = QComboBox()
        self.ptype.addItems(["Quarterly", "Annual"])
        self.ptype.currentTextChanged.connect(self._period_changed)
        form.addRow("Reporting frequency", self.ptype)
        self.date = QDateEdit()
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd MMM yyyy")
        self.date.dateChanged.connect(self._period_changed)
        form.addRow("Reporting date", self.date)
        for key, label in (("reporting_period", "Reporting period"),
                           ("financial_year", "Financial year"), ("currency", "Currency")):
            e = QLineEdit()
            e.textEdited.connect(lambda t, k=key: self._set(k, t))
            self.edits[key] = e
            form.addRow(label, e)
        for key, label in (("prepared_by", "Prepared by"), ("reviewed_by", "Reviewed by"),
                           ("approved_by", "Approved by")):
            e = QLineEdit()
            e.textEdited.connect(lambda t, k=key: self._set(k, t))
            self.edits[key] = e
            form.addRow(label, e)
        self.v.addWidget(form_box)
        btns = QHBoxLayout()
        b = button("Save as default company profile", "mint",
                   "Stores entity details so they can be reused in future periods")
        b.clicked.connect(self._save_profile)
        b2 = button("Load saved company profile", "ghost")
        b2.clicked.connect(self._load_profile)
        b3 = button("Start next period \u27a1", "lav",
                    "Keeps company details, moves to the next period and clears the figures")
        b3.clicked.connect(self._next_period)
        for x in (b, b2, b3):
            btns.addWidget(x)
        btns.addStretch(1)
        self.v.addLayout(btns)
        box = QGroupBox("Saved periods")
        h = QHBoxLayout(box)
        self.periods = QComboBox()
        self.periods.setMinimumWidth(320)
        bs, bl, bd = button("Save current", "mint"), button("Load", ""), button("Delete", "danger")
        bs.clicked.connect(self._save_period)
        bl.clicked.connect(self._load_period)
        bd.clicked.connect(self._delete_period)
        for x in (self.periods, bs, bl, bd):
            h.addWidget(x)
        h.addStretch(1)
        self.v.addWidget(box)
        self.finish()

    def _set(self, key: str, text: str) -> None:
        setattr(self.ctx.company, key, text)
        self.ctx.changed()

    def _period_changed(self, *_):
        if getattr(self, "_loading", False):
            return
        c = self.ctx.company
        c.period_type = self.ptype.currentText()
        qd = self.date.date()
        d = dt.date(qd.year(), qd.month(), qd.day())
        c.reporting_date = d.isoformat()
        c.reporting_period = period_label(d, c.period_type)
        c.financial_year = str(d.year)
        for k in ("reporting_period", "financial_year"):
            self.edits[k].setText(getattr(c, k))
        self.ctx.changed()
        q_end = add_months_end(dt.date(d.year, 3 * ((d.month - 1) // 3) + 1, 1), 2)
        if c.period_type == "Quarterly" and d != q_end:
            self.ctx.toast("info", f"{d.isoformat()} is not a quarter-end ({q_end.isoformat()}).")

    def load_inputs(self) -> None:
        self._loading = True
        c = self.ctx.company
        for k, e in self.edits.items():
            e.setText(getattr(c, k))
        self.ptype.setCurrentText(c.period_type)
        d = parse_iso(c.reporting_date) or dt.date.today()
        self.date.setDate(QDate(d.year, d.month, d.day))
        self._loading = False
        self._fill_periods()

    def _fill_periods(self) -> None:
        self.periods.clear()
        for p in self.ctx.db.list_periods():
            self.periods.addItem(p["name"])

    def _save_profile(self) -> None:
        keys = ("company_name", "head_office_name", "branch_name", "head_office_country",
                "branch_country", "regulator", "period_type", "currency", "prepared_by",
                "reviewed_by", "approved_by")
        self.ctx.db.set("company_profile", {k: getattr(self.ctx.company, k) for k in keys})
        self.ctx.audit("company_profile_saved", self.ctx.company.company_name)
        self.ctx.toast("ok", "Company profile saved as the default.")

    def _load_profile(self) -> None:
        prof = self.ctx.db.get("company_profile")
        if not prof:
            self.ctx.toast("error", "No saved company profile yet.")
            return
        for k, v in prof.items():
            setattr(self.ctx.company, k, v)
        self.load_inputs()
        self.ctx.changed()
        self.ctx.toast("ok", "Company profile loaded.")

    def _save_period(self) -> None:
        if save_current_period(self.ctx, self):
            self._fill_periods()

    def _load_period(self) -> None:
        name = self.periods.currentText()
        data = self.ctx.db.load_period(name) if name else None
        if not data:
            self.ctx.toast("error", "Select a saved period first.")
            return
        if QMessageBox.question(self, "Load period", f"Replace current data with '{name}'?") != \
                QMessageBox.StandardButton.Yes:
            return
        self.ctx.load_payload(data)
        self.ctx.audit("period_loaded", name)
        self.ctx.loaded()
        self.ctx.toast("ok", f"Loaded {name}.")

    def _delete_period(self) -> None:
        name = self.periods.currentText()
        if name and QMessageBox.question(self, "Delete period", f"Delete saved period '{name}'?") \
                == QMessageBox.StandardButton.Yes:
            self.ctx.db.delete_period(name)
            self.ctx.audit("period_deleted", name)
            self._fill_periods()
            self.ctx.toast("ok", "Saved period deleted.")

    def _next_period(self) -> None:
        c = self.ctx.company
        d = parse_iso(c.reporting_date)
        if not d:
            self.ctx.toast("error", "Set a valid reporting date first.")
            return
        nd = next_period_date(d, c.period_type)
        ans = QMessageBox.question(
            self, "Start next period",
            f"Move to {period_label(nd, c.period_type)} (ending {nd.isoformat()})?\n\n"
            "The current period is saved first. Company details are kept; all figures, the "
            "claims-period confirmation and the capital inputs are cleared.")
        if ans != QMessageBox.StandardButton.Yes:
            return
        if not save_current_period(self.ctx, self, silent=True):
            return
        keep_names = list(self.ctx.inp.lob_names)
        self.ctx.inp = Inputs()
        self.ctx.inp.lob_names = keep_names
        c.reporting_date = nd.isoformat()
        c.reporting_period = period_label(nd, c.period_type)
        c.financial_year = str(nd.year)
        self.ctx.audit("next_period_started", c.reporting_period, "reporting_date", d.isoformat(),
                       nd.isoformat())
        self.ctx.loaded()
        self.ctx.toast("ok", f"Ready for {c.reporting_period}. Previous period saved.")


# ---- 3. Premium method -----------------------------------------------------------------------
class PremiumPage(Page):
    HEAD = ["Line of business", "Gross written\npremium\n(GP)",
            "Reinsurance\nwritten premium\n(RI)", "Net written\npremium\n= GP - RI",
            "Max RI deduction\n= 50% of GP", "RI deducted\n= min(RI, 50% GP)",
            "Adjusted net\npremium\n= GP - RI deducted", "Coefficient",
            "Required solvency\n= adjusted x coef."]

    def __init__(self, ctx):
        super().__init__(ctx, "Premium Method - Article 141",
                         "Required solvency is calculated separately for each line of business.")
        b = button("\u2b07  Import full template", "mint")
        b.clicked.connect(lambda: run_import(ctx, self, {"premium", "claims", "equity", "ifrs", "capital"}, "all sheets"))
        bc = button("Clear premium", "ghost")
        bc.clicked.connect(self._clear)
        self.head_right.addWidget(b)
        self.head_right.addWidget(bc)
        self.info = Banner()
        self.v.addWidget(self.info)
        self.g = Grid(self.HEAD, ["text", "input", "input", "calc", "calc", "calc", "calc", "pct",
                                  "calc"], N_ROWS + 1, first_col=210)
        self.g.horizontalHeader().setFixedHeight(62)
        for r in range(N_ROWS + 1):
            self.g.make_editable(r, 0, r == N_ROWS - 1)
        for c in (1, 2):
            self.g.make_editable(N_ROWS, c, False)
        self.g.style_row(N_ROWS, "total")
        self.g.edited.connect(self._edited)
        self.g.invalid.connect(lambda m: ctx.toast("error", m))
        self.g.fit_height()
        self.v.addWidget(self.g)
        self.work = QLabel("Net written premium = Gross - Reinsurance.   Adjusted net premium = "
                           "Gross - min(Reinsurance, 50% of Gross).   Required solvency = "
                           "Adjusted net premium x coefficient.\nTip: you can paste a block of "
                           "numbers copied from Excel (Ctrl+V) into the input columns.")
        self.work.setWordWrap(True)
        self.work.setObjectName("PageSub")
        self.v.addWidget(self.work)
        self.finish()

    def _edited(self, r, c, v):
        inp = self.ctx.inp
        if c == 0:
            inp.lob_names[r] = v
        elif c == 1:
            inp.gwp[r] = v
        elif c == 2:
            inp.ri_wp[r] = v
        self.ctx.changed()

    def _clear(self) -> None:
        if QMessageBox.question(self, "Clear premium", "Clear all premium figures?") == \
                QMessageBox.StandardButton.Yes:
            self.ctx.inp.gwp = _zeros(N_ROWS)
            self.ctx.inp.ri_wp = _zeros(N_ROWS)
            self.ctx.audit("cleared", "premium")
            self.ctx.loaded()

    def load_inputs(self) -> None:
        inp = self.ctx.inp
        for i in range(N_ROWS):
            self.g.put(i, 0, inp.lob_names[i])
            self.g.put(i, 1, inp.gwp[i])
            self.g.put(i, 2, inp.ri_wp[i])

    def refresh(self) -> None:
        r = self.ctx.result
        rows = {x["i"]: x for x in r.premium["rows"]}
        for i in range(N_ROWS):
            x = rows.get(i)
            for c in (3, 4, 5, 6, 7, 8):
                self.g.put(i, c, None)
            self.g.tint(i, 5, None)
            if x:
                for c, k in ((3, "net"), (4, "cap"), (5, "ri_deducted"), (6, "adjusted"),
                             (7, "coef"), (8, "required")):
                    self.g.put(i, c, x[k])
                if x["capped"]:
                    self.g.tint(i, 5, PASTEL["amber"], "Reinsurance exceeds 50% of gross - "
                                                       "deduction limited to the 50% cap.")
        t = r.premium["totals"]
        for c, k in ((1, "gross"), (2, "ri"), (3, "net"), (4, "cap"), (5, "ri_deducted"),
                     (6, "adjusted"), (8, "required")):
            self.g.put(N_ROWS, c, t[k])
        self.g.put(N_ROWS, 0, "TOTAL")
        d = parse_iso(self.ctx.company.reporting_date)
        self.info.set(f"Coefficient set: {SET_LABELS[r.coef_set]}.  Premium period: "
                      f"{premium_window_label(d) or 'set the reporting date'}.  "
                      f"Total premium-method requirement (S2): {fmt(t['required'])} KWD.",
                      "warn" if r.compliance["status"] == "DISCREPANCY" else "info")


# ---- 4. Claims method --------------------------------------------------------------------------
class ClaimsPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Claims Method - Article 141",
                         "Three-year historical average of claims paid, per line of business.")
        b = button("\u2b07  Import full template", "mint")
        b.clicked.connect(lambda: run_import(ctx, self, {"premium", "claims", "equity", "ifrs", "capital"}, "all sheets"))
        bc = button("Clear claims", "ghost")
        bc.clicked.connect(self._clear)
        self.head_right.addWidget(b)
        self.head_right.addWidget(bc)
        box = QGroupBox("Historical periods (required)")
        f = QGridLayout(box)
        self.pe = []
        for y in range(3):
            f.addWidget(QLabel(["Year 1 (oldest)", "Year 2", "Year 3 (latest)"][y]), 0, y)
            e = QLineEdit()
            e.textEdited.connect(lambda t, k=y: self._period_edit(k, t))
            f.addWidget(e, 1, y)
            self.pe.append(e)
        bu = button("Use periods from reporting date", "ghost")
        bu.clicked.connect(self._auto_periods)
        f.addWidget(bu, 1, 3)
        self.confirm = QCheckBox("I confirm these are the three historical 12-month periods "
                                 "used, and that current-year figures have not been substituted "
                                 "for them.")
        self.confirm.toggled.connect(self._confirm)
        f.addWidget(self.confirm, 2, 0, 1, 4)
        self.state = Banner()
        f.addWidget(self.state, 3, 0, 1, 4)
        self.v.addWidget(box)
        self.kinds = ["text"] + ["input"] * 6 + ["calc"] * 5 + ["pct", "calc"]
        self.g = Grid(self._heads(), self.kinds, N_ROWS + 1, stretch=False, min_col=110)
        self.g.setColumnWidth(0, 200)
        for c in range(1, 14):
            self.g.setColumnWidth(c, 152 if c <= 6 else 136)
        self.g.horizontalHeader().setFixedHeight(66)
        for r in range(N_ROWS + 1):
            self.g.make_editable(r, 0, r == N_ROWS - 1)
        for c in range(1, 7):
            self.g.make_editable(N_ROWS, c, False)
        self.g.style_row(N_ROWS, "total")
        self.g.edited.connect(self._edited)
        self.g.invalid.connect(lambda m: ctx.toast("error", m))
        self.g.fit_height()
        self.g.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.v.addWidget(self.g)
        w = QLabel("Average = total of three years / 3.   Max RI deduction = 50% of average "
                   "gross.   Adjusted net claims = average gross - min(average RI, 50% of "
                   "average gross).   Required solvency = adjusted net claims x coefficient.")
        w.setWordWrap(True)
        w.setObjectName("PageSub")
        self.v.addWidget(w)
        self.finish()

    def _labels(self) -> list:
        return claims_labels(self.ctx.company, self.ctx.inp)

    def _heads(self) -> list:
        lab = self._labels()
        return (["Line of business"] + [f"Gross claims paid\nYear {y + 1}\n{lab[y]}" for y in range(3)]
                + [f"RI recoveries\nYear {y + 1}\n{lab[y]}" for y in range(3)]
                + ["Average gross\nclaims (A)", "Average RI\nrecoveries (B)", "Net claims\n(A - B)",
                   "Max RI deduction\n= 50% of (A)", "Adjusted net claims\n= A - min(B, 50% A)",
                   "Coefficient", "Required\nsolvency"])

    def _period_edit(self, y: int, text: str) -> None:
        self.ctx.inp.claims_periods[y] = text
        if self.ctx.inp.claims_confirmed:
            self.ctx.inp.claims_confirmed = False
            self.ctx.audit("claims_periods_unconfirmed", "claims", f"year{y + 1}", "", text)
        self.g.setHorizontalHeaderLabels(self._heads())
        self.ctx.changed()
        self.refresh_state()

    def _auto_periods(self) -> None:
        d = parse_iso(self.ctx.company.reporting_date)
        if not d:
            self.ctx.toast("error", "Set the reporting date first.")
            return
        self.ctx.inp.claims_periods = claims_year_labels(d)
        self.ctx.inp.claims_confirmed = False
        self.load_inputs()
        self.ctx.changed()
        self.ctx.toast("info", "Periods filled from the reporting date - please confirm them.")

    def _confirm(self, on: bool) -> None:
        if getattr(self, "_loading", False):
            return
        if on and not all(p.strip() for p in self.ctx.inp.claims_periods):
            self.confirm.blockSignals(True)
            self.confirm.setChecked(False)
            self.confirm.blockSignals(False)
            self.ctx.toast("error", "Enter or generate all three period labels before confirming.")
            return
        self.ctx.inp.claims_confirmed = on
        self.ctx.audit("claims_periods_confirmed" if on else "claims_periods_unconfirmed",
                       "claims", "periods", "", "; ".join(self._labels()))
        self.ctx.changed()
        self.refresh_state()

    def _edited(self, r, c, v):
        inp = self.ctx.inp
        if c == 0:
            inp.lob_names[r] = v
        elif 1 <= c <= 3:
            inp.claims_gross[r][c - 1] = v
        elif 4 <= c <= 6:
            inp.claims_ri[r][c - 4] = v
        self.ctx.changed()

    def _clear(self) -> None:
        if QMessageBox.question(self, "Clear claims", "Clear all claims figures?") == \
                QMessageBox.StandardButton.Yes:
            self.ctx.inp.claims_gross = [[0.0] * 3 for _ in range(N_ROWS)]
            self.ctx.inp.claims_ri = [[0.0] * 3 for _ in range(N_ROWS)]
            self.ctx.inp.claims_confirmed = False
            self.ctx.audit("cleared", "claims")
            self.ctx.loaded()

    def load_inputs(self) -> None:
        self._loading = True
        inp = self.ctx.inp
        auto = claims_year_labels(parse_iso(self.ctx.company.reporting_date))
        for y in range(3):
            self.pe[y].setText(inp.claims_periods[y])
            self.pe[y].setPlaceholderText(auto[y] or "e.g. Q4-2022 to Q3-2023")
        self.confirm.setChecked(inp.claims_confirmed)
        self._loading = False
        self.g.setHorizontalHeaderLabels(self._heads())
        for i in range(N_ROWS):
            self.g.put(i, 0, inp.lob_names[i])
            for y in range(3):
                self.g.put(i, 1 + y, inp.claims_gross[i][y])
                self.g.put(i, 4 + y, inp.claims_ri[i][y])

    def refresh_state(self) -> None:
        if self.ctx.inp.claims_confirmed:
            self.state.set("Periods confirmed: " + "  |  ".join(
                f"Y{y + 1} = {self._labels()[y]}" for y in range(3)), "ok")
        else:
            self.state.set("Periods NOT confirmed - results are DRAFT. Identify the three "
                           "historical periods and tick the confirmation.", "warn")

    def refresh(self) -> None:
        r = self.ctx.result
        rows = {x["i"]: x for x in r.claims["rows"]}
        for i in range(N_ROWS):
            x = rows.get(i)
            for c in range(7, 14):
                self.g.put(i, c, None)
            self.g.tint(i, 11, None)
            if x:
                for c, k in ((7, "avg_gross"), (8, "avg_ri"), (9, "net"), (10, "cap"),
                             (11, "adjusted"), (12, "coef"), (13, "required")):
                    self.g.put(i, c, x[k])
                if x["capped"]:
                    self.g.tint(i, 11, PASTEL["amber"], "Average RI recoveries exceed 50% of "
                                                       "average gross claims - limited to 50%.")
        t = r.claims["totals"]
        for y in range(3):
            self.g.put(N_ROWS, 1 + y, t["gc"][y])
            self.g.put(N_ROWS, 4 + y, t["rc"][y])
        for c, k in ((7, "avg_gross"), (8, "avg_ri"), (9, "net"), (10, "cap"), (11, "adjusted"),
                     (13, "required")):
            self.g.put(N_ROWS, c, t[k])
        self.g.put(N_ROWS, 0, "TOTAL")
        self.refresh_state()


# ---- reconciliation widget (shared by Net Assets and IFRS 17 pages) ----------------------------
class ReconPanel(QFrame):
    ROWS = [("ins", "IFRS 17: net insurance contract liabilities (gross LRC + LIC)"),
            ("ri", "IFRS 17: net reinsurance contract assets (RI LRC + LIC)"),
            ("tot", "IFRS 17 total"),
            ("led", "Equity and A&L:  L1 + L2 - A1 - A2"),
            ("diff", "Difference (must be nil)"),
            ("dg", "  of which gross only:  IFRS 17 - (L1 - A1)"),
            ("dr", "  of which reinsurance only:  IFRS 17 - (L2 - A2)")]

    def __init__(self):
        super().__init__()
        self.setObjectName("Card")
        shadow(self)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.addWidget(section_label("Reconciliation: IFRS 17 breakup vs Equity and A&L"))
        g = QGridLayout()
        g.setHorizontalSpacing(18)
        self.vals = {}
        for n, (k, lab) in enumerate(self.ROWS):
            g.addWidget(QLabel(lab), n, 0)
            val = QLabel("-")
            val.setAlignment(Qt.AlignmentFlag.AlignRight)
            g.addWidget(val, n, 1)
            self.vals[k] = val
        g.setColumnStretch(0, 1)
        v.addLayout(g)
        self.status = Banner()
        v.addWidget(self.status)
        note = QLabel("Template sign convention: reinsurance-side balances are entered so that "
                      "their net total is on a liability-positive basis (reinsurance assets "
                      "negative); no balance is counted twice.")
        note.setWordWrap(True)
        note.setObjectName("KpiSub")
        v.addWidget(note)

    def update_result(self, res: Result) -> None:
        f = res.ifrs
        for k, v in (("ins", f["net_insurance_liabilities"]), ("ri", f["net_reinsurance"]),
                     ("tot", f["net_insurance_liabilities"] + f["net_reinsurance"]),
                     ("led", f["ledger_total"]), ("diff", f["diff"]), ("dg", f["diff_gross"]),
                     ("dr", f["diff_ri"])):
            self.vals[k].setText(fmt(v))
            self.vals[k].setStyleSheet(f"color:{PASTEL['red_d']};font-weight:700;"
                                       if k == "diff" and abs(v) > TOL else "")
        if f["status"] == "ok":
            self.status.set("\u2714 Reconciled - the IFRS 17 breakup agrees with Equity and A&L.", "ok")
        elif f["status"] == "mismatch":
            self.status.set(f"\u2716 Difference of {fmt(f['diff'])} KWD - review the IFRS 17 "
                            "breakup and the insurance / reinsurance contract balances.", "error")
        else:
            self.status.set("No IFRS 17 or contract-balance data entered yet.", "info")


# ---- 5. Net assets and liabilities ---------------------------------------------------------------
class NetAssetsPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Net Assets and Liabilities",
                         "Based on the Equity and A&L worksheet. Net assets = total assets - "
                         "total liabilities.")
        b = button("\u2b07  Import full template", "mint")
        b.clicked.connect(lambda: run_import(ctx, self, {"premium", "claims", "equity", "ifrs", "capital"}, "all sheets"))
        self.head_right.addWidget(b)
        self.banner = Banner()
        self.v.addWidget(self.banner)
        row = QHBoxLayout()
        row.setSpacing(14)
        left, right = QVBoxLayout(), QVBoxLayout()
        self.g = Grid(["Asset / liability class", "Ref", "Amount (KWD)"],
                      ["label", "label", "input"], 14, first_col=215, min_col=95)
        self.rowmap = {}
        self.g.put(0, 0, "ASSETS")
        for n, (k, name, ref) in enumerate(ASSET_ITEMS):
            self.g.put(1 + n, 0, name)
            self.g.put(1 + n, 1, ref)
            self.rowmap[1 + n] = ("assets", k)
        self.g.put(7, 0, "Total assets")
        self.g.put(7, 1, "A = sum A1-A6")
        self.g.put(8, 0, "LIABILITIES")
        for n, (k, name, ref) in enumerate(LIAB_ITEMS):
            self.g.put(9 + n, 0, name)
            self.g.put(9 + n, 1, ref)
            self.rowmap[9 + n] = ("liabilities", k)
        self.g.put(12, 0, "Total liabilities")
        self.g.put(12, 1, "L = sum L1-L3")
        self.g.put(13, 0, "Net assets / (liability)")
        self.g.put(13, 1, "X = A - L")
        for r in (0, 7, 8, 12, 13):
            self.g.make_editable(r, 2, False)
        for r, kind in ((0, "section"), (7, "total"), (8, "section"), (12, "total"),
                        (13, "grand")):
            self.g.style_row(r, kind)
        self.g.edited.connect(self._edited)
        self.g.invalid.connect(lambda m: ctx.toast("error", m))
        self.g.fit_height()
        left.addWidget(self.g, 0, Qt.AlignmentFlag.AlignTop)
        left.addStretch(1)
        row.addLayout(left, 3)
        self.recon = ReconPanel()
        right.addWidget(self.recon)
        box = QGroupBox("Non-real assets (Equity and A&L list)")
        bl = QVBoxLayout(box)
        self.nr = Grid(["Non-real asset", "Amount (KWD)"], ["text", "input"], 11, min_col=120)
        self.nr.make_editable(10, 0, False)
        self.nr.make_editable(10, 1, False)
        self.nr.style_row(10, "total")
        self.nr.edited.connect(self._nr_edited)
        self.nr.invalid.connect(lambda m: ctx.toast("error", m))
        self.nr.fit_height()
        bl.addWidget(self.nr)
        self.deduct = QCheckBox("Deduct non-real assets from the net assets used for solvency "
                                "(the template does NOT deduct them)")
        self.deduct.toggled.connect(self._deduct)
        bl.addWidget(self.deduct)
        right.addWidget(box)
        right.addStretch(1)
        row.addLayout(right, 2)
        self.v.addLayout(row)
        self.finish()

    def _edited(self, r, c, v):
        grp, key = self.rowmap[r]
        getattr(self.ctx.inp, grp)[key] = v
        self.ctx.changed()

    def _nr_edited(self, r, c, v):
        self.ctx.inp.non_real[r][c] = v
        self.ctx.changed()

    def _deduct(self, on):
        if getattr(self, "_loading", False):
            return
        self.ctx.settings.deduct_non_real = on
        self.ctx.audit("setting_changed", "settings", "deduct_non_real", not on, on)
        self.ctx.changed()

    def load_inputs(self) -> None:
        inp = self.ctx.inp
        for r, (grp, key) in self.rowmap.items():
            self.g.put(r, 2, getattr(inp, grp)[key])
        for i in range(10):
            self.nr.put(i, 0, inp.non_real[i][0])
            self.nr.put(i, 1, inp.non_real[i][1])
        self._loading = True
        self.deduct.setChecked(self.ctx.settings.deduct_non_real)
        self._loading = False

    def refresh(self) -> None:
        r = self.ctx.result
        a = r.al
        self.g.put(7, 2, a["total_assets"])
        self.g.put(12, 2, a["total_liabilities"])
        self.g.put(13, 2, a["net_assets"])
        self.g.tint(13, 2, PASTEL["red"] if a["net_assets"] < 0 else None)
        self.nr.put(10, 0, "Total non-real assets")
        self.nr.put(10, 1, a["non_real"])
        if a["net_assets"] < 0:
            self.banner.set(f"Net assets are NEGATIVE: {fmt(a['net_assets'])} KWD.", "error")
        else:
            self.banner.set(f"Net assets: {fmt(a['net_assets'])} KWD"
                            + (f"  |  used for solvency after non-real assets: "
                               f"{fmt(a['net_for_solvency'])} KWD" if a["deducted"] else ""), "ok")
        self.recon.update_result(r)


# ---- 6. IFRS 17 breakup ---------------------------------------------------------------------------
class IFRSPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "IFRS 17 Breakup",
                         "Gross and reinsurance balances, with the template's formulas and signs.")
        b = button("\u2b07  Import full template", "mint")
        b.clicked.connect(lambda: run_import(ctx, self, {"premium", "claims", "equity", "ifrs", "capital"}, "all sheets"))
        self.head_right.addWidget(b)
        grid = QGridLayout()
        grid.setSpacing(14)
        self.grids = {}
        for n, (blk, (title, items)) in enumerate(IFRS_BLOCKS.items()):
            box = QGroupBox(title)
            lay = QVBoxLayout(box)
            g = Grid(["Particulars", "Sign in formula", "Amount (KWD)"],
                     ["label", "label", "input"], len(items) + 1, min_col=110, first_col=210)
            for i, (k, lab, sign, hint) in enumerate(items):
                g.put(i, 0, lab)
                g.put(i, 1, ("+" if sign > 0 else "-") + ("  (enter negative)" if hint else ""))
                if hint:
                    g.item(i, 0).setToolTip(f"{lab}: {hint}")
                    g.tint(i, 2, "#FFF8E1", hint)
            last = len(items)
            g.put(last, 0, title.split(" - ")[0])
            g.make_editable(last, 2, False)
            g.style_row(last, "total")
            g.edited.connect(lambda r, c, v, b=blk, its=items: self._edited(b, its, r, v))
            g.invalid.connect(lambda m: ctx.toast("error", m))
            g.fit_height()
            lay.addWidget(g)
            self.grids[blk] = g
            grid.addWidget(box, n // 2, n % 2)
        self.v.addLayout(grid)
        note = Banner("Discounting rows are ADDED by the template formula even though they are "
                      "labelled '-': enter discounting as a negative number. Premium receivables, "
                      "DAC and claims receivables are deducted by the formula: enter them as "
                      "positive numbers.", "info")
        self.v.addWidget(note)
        self.recon = ReconPanel()
        self.v.addWidget(self.recon)
        self.finish()

    def _edited(self, blk, items, r, v):
        self.ctx.inp.ifrs[blk][items[r][0]] = v
        self.ctx.changed()

    def load_inputs(self) -> None:
        for blk, (title, items) in IFRS_BLOCKS.items():
            for i, (k, *_r) in enumerate(items):
                self.grids[blk].put(i, 2, self.ctx.inp.ifrs[blk][k])

    def refresh(self) -> None:
        r = self.ctx.result
        for blk, (title, items) in IFRS_BLOCKS.items():
            self.grids[blk].put(len(items), 2, r.ifrs["totals"][blk])
        self.recon.update_result(r)


# ---- 7. Investment risk and capital ----------------------------------------------------------------
class CapitalPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Investment Risk and Capital",
                         "Configurable capital inputs. Nothing on this page is estimated by the "
                         "application.")
        b = button("\u2b07  Import full template", "mint",
                   "Imports all sheets of the Kuwait Solvency template in one click")
        b.clicked.connect(lambda: run_import(ctx, self, {"premium", "claims", "equity", "ifrs", "capital"}, "all sheets"))
        self.head_right.addWidget(b)
        self.v.addWidget(Banner("Investment-risk factors, " + ("S1, " if USE_S1 else "")
                                + "BCAR and any additional capital "
                                "must be user-provided or based on a documented, approved "
                                "methodology - record the source below each figure.", "info"))
        box = QGroupBox("Capital inputs (KWD)")
        g = QGridLayout(box)
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(8)
        g.addWidget(QLabel("<b>Item</b>"), 0, 0)
        g.addWidget(QLabel("<b>Amount</b>"), 0, 1)
        g.addWidget(QLabel("<b>Source / methodology reference</b>"), 0, 2)
        self.spins, self.refs = {}, {}
        for n, (key, label) in enumerate([
                ("investment_risk", "Investment risk / market risk (IR)"),
                *([("s1", "Minimum capital requirement (S1)")] if USE_S1 else []),
                ("bcar", "BCAR capital requirement"),
                ("additional_capital", "Additional capital requirement (where applicable)")]):
            g.addWidget(QLabel(label), n + 1, 0)
            s = spin()
            s.valueChanged.connect(lambda v, k=key: self._val(k, v))
            g.addWidget(s, n + 1, 1)
            e = QLineEdit()
            e.setPlaceholderText("e.g. IRU circular / approved internal model reference")
            e.textEdited.connect(lambda t, k=key: self._ref(k, t))
            g.addWidget(e, n + 1, 2)
            self.spins[key], self.refs[key] = s, e
        g.addWidget(QLabel("Treatment of additional capital"), 5, 0)
        self.mode = QComboBox()
        for k, v in ADD_MODES.items():
            self.mode.addItem(v, k)
        self.mode.currentIndexChanged.connect(self._mode)
        g.addWidget(self.mode, 5, 1, 1, 2)
        g.setColumnStretch(2, 1)
        self.v.addWidget(box)
        self.life = QGroupBox("Life insurance requirement (S4) - optional, disabled for general insurance branches")
        self.life.setCheckable(True)
        self.life.setChecked(False)
        ll = QVBoxLayout(self.life)
        self.lg = Grid(["Line", "Gross sum at risk /\nreserves", "Reinsurance\nshare",
                        "50% of gross", "RI deducted\n= min(50%, RI)", "Net amount",
                        "Coefficient", "Required\nsolvency"],
                       ["label", "input", "input", "calc", "calc", "calc", "pct", "calc"],
                       len(LIFE_LINES) + 1, min_col=110, first_col=240)
        for i, (lab, coef) in enumerate(LIFE_LINES):
            self.lg.put(i, 0, lab)
        self.lg.put(len(LIFE_LINES), 0, "TOTAL (S4)")
        for c in (1, 2):
            self.lg.make_editable(len(LIFE_LINES), c, False)
        self.lg.style_row(len(LIFE_LINES), "total")
        self.lg.edited.connect(self._life_edited)
        self.lg.invalid.connect(lambda m: ctx.toast("error", m))
        self.lg.horizontalHeader().setFixedHeight(56)
        self.lg.fit_height()
        ll.addWidget(self.lg)
        self.life.toggled.connect(self._life_toggle)
        self.v.addWidget(self.life)
        sb = QGroupBox("Capital build-up")
        sg = QGridLayout(sb)
        self.sv = {}
        for n, (k, lab) in enumerate([("y", "Non-life capital  Y = max(S2, S3)"),
                                      ("s4", "Life capital (S4)"), ("ir", "Investment risk (IR)"),
                                      ("z", "Required risk capital  Z = Y + S4 + IR"),
                                      ("s", "Total minimum required capital  S")]):
            sg.addWidget(QLabel(lab), n, 0)
            v = QLabel("-")
            v.setAlignment(Qt.AlignmentFlag.AlignRight)
            sg.addWidget(v, n, 1)
            self.sv[k] = v
        sg.setColumnStretch(0, 1)
        self.v.addWidget(sb)
        self.finish()

    def _val(self, key, v):
        if getattr(self, "_loading", False):
            return
        setattr(self.ctx.inp, key, v)
        self.ctx.changed()

    def _ref(self, key, t):
        self.ctx.inp.refs[key] = t
        self.ctx.changed()

    def _mode(self):
        if getattr(self, "_loading", False):
            return
        old = self.ctx.settings.additional_mode
        self.ctx.settings.additional_mode = self.mode.currentData()
        self.ctx.audit("setting_changed", "settings", "additional_mode", old,
                       self.ctx.settings.additional_mode)
        self.ctx.changed()

    def _life_toggle(self, on):
        if getattr(self, "_loading", False):
            return
        self.ctx.inp.life_enabled = on
        self.ctx.audit("setting_changed", "life", "enabled", not on, on)
        self.ctx.changed()

    def _life_edited(self, r, c, v):
        self.ctx.inp.life[r][c - 1] = v
        self.ctx.changed()

    def load_inputs(self) -> None:
        self._loading = True
        inp = self.ctx.inp
        for k, s in self.spins.items():
            s.setValue(_f(getattr(inp, k)))
            self.refs[k].setText(inp.refs.get(k, ""))
        self.mode.setCurrentIndex(max(0, self.mode.findData(self.ctx.settings.additional_mode)))
        self.life.setChecked(inp.life_enabled)
        for i in range(len(LIFE_LINES)):
            self.lg.put(i, 1, inp.life[i][0])
            self.lg.put(i, 2, inp.life[i][1])
        self._loading = False

    def refresh(self) -> None:
        r = self.ctx.result
        for i, row in enumerate(r.life["rows"]):
            for c, k in ((3, "cap"), (4, "deducted"), (5, "net"), (6, "coef"), (7, "required")):
                self.lg.put(i, c, row[k])
        n = len(LIFE_LINES)
        self.lg.put(n, 1, sum(x["gross"] for x in r.life["rows"]))
        self.lg.put(n, 2, sum(x["ri"] for x in r.life["rows"]))
        self.lg.put(n, 7, sum(x["required"] for x in r.life["rows"]))
        c = r.capital
        for k in ("y", "s4", "ir", "z", "s"):
            self.sv[k].setText(fmt(c[k]))
        self.sv["z"].setStyleSheet("font-weight:700;")
        self.sv["s"].setStyleSheet("font-weight:700;")


# ---- 8. Solvency assessment --------------------------------------------------------------------------
class SolvencyPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Solvency Assessment",
                         "Capital build-up, Article 144 status and validation findings.")
        bs = button("\U0001f4be  Save period", "lav")
        bs.clicked.connect(lambda: save_current_period(ctx, self))
        self.head_right.addWidget(bs)
        self.b144 = Banner()
        self.v.addWidget(self.b144)
        row = QHBoxLayout()
        row.setSpacing(14)
        self.g = Grid(["Capital item", "Formula", "Amount (KWD)"], ["label", "label", "calc"],
                      13 if USE_S1 else 12,
                      first_col=290)
        items = [("x", "Net assets / (liability) as per IFRS 17", "(X)"),
                 ("s2", "Minimum capital - premium method", "(S2)"),
                 ("s3", "Minimum capital - claims method", "(S3)"),
                 ("y", "Minimum required capital for non-life", "Y = max(S2, S3)"),
                 ("s4", "Required capital for life", "(S4)"),
                 ("ir", "Investment risk (market risk)", "(IR)"),
                 ("z", "Minimum required risk capital", "Z = Y + S4 + IR"),
                 *([("s1", "Minimum capital requirement", "(S1)")] if USE_S1 else []),
                 ("bcar", "BCAR capital requirement", "(BCAR)"),
                 ("additional", "Additional capital requirement", "(per treatment setting)"),
                 ("s", "Total minimum required capital",
                  "S = max(S1, BCAR, Z)" if USE_S1 else "S = max(BCAR, Z)"),
                 ("surplus", "Surplus / (deficit)", "(X - S)"),
                 ("ratio", "Solvency ratio", "(X) / (S)")]
        self.keys = [k for k, _, _ in items]
        for i, (k, lab, form) in enumerate(items):
            self.g.put(i, 0, lab)
            self.g.put(i, 1, form)
            if k in ("y", "z", "s", "surplus", "ratio"):
                self.g.style_row(i, "grand" if k in ("s", "ratio") else "total")
        self.g.fit_height()
        row.addWidget(self.g, 3)
        right = QVBoxLayout()
        right.setSpacing(12)
        self.c144 = QLabel()
        self.c144.setWordWrap(True)
        self.c144.setTextFormat(Qt.TextFormat.RichText)
        lay = QVBoxLayout()
        lay.addWidget(section_label("Article 144 - regulatory status"))
        lay.addWidget(self.c144)
        right.addWidget(card(lay))
        lay2 = QVBoxLayout()
        lay2.addWidget(section_label("Coefficient basis"))
        self.ccoef = QLabel()
        self.ccoef.setWordWrap(True)
        lay2.addWidget(self.ccoef)
        right.addWidget(card(lay2))
        right.addStretch(1)
        row.addLayout(right, 2)
        self.v.addLayout(row)
        self.chart = ChartCanvas(draw_capital_chart, 280)
        lay3 = QVBoxLayout()
        lay3.addWidget(self.chart)
        self.v.addWidget(card(lay3))
        self.v.addWidget(section_label("Validation findings"))
        self.issues = QListWidget()
        self.issues.setMinimumHeight(200)
        self.v.addWidget(self.issues)
        self.finish()

    def refresh(self) -> None:
        r = self.ctx.result
        c = r.capital
        for i, k in enumerate(self.keys):
            v = c[k]
            if k == "ratio":
                self.g.put(i, 2, fmt_pct(v))
            else:
                self.g.put(i, 2, v)
        self.g.tint(11, 2, PASTEL["red"] if c["surplus"] < 0 else None)
        a = r.art144
        self.b144.set(f"{fmt_pct(c['ratio'])}  -  {a['title']}", a["level"])
        acts = "".join(f"<li>{x}</li>" for x in a["actions"])
        self.c144.setText(f"<b>{a['title']}</b><br>{a['text']}"
                          + (f"<ul>{acts}</ul>" if acts else "")
                          + "<br><i>Band boundaries are applied as lower-bound inclusive "
                            "(e.g. exactly 75% falls in the 75%-100% band).</i>")
        self.ccoef.setText(r.compliance["text"])
        self.chart.update_chart(r)
        self.issues.clear()
        icons = {"error": "\u2716", "warning": "\u26a0", "info": "\u2139"}
        order = {"error": 0, "warning": 1, "info": 2}
        for i in sorted(r.issues, key=lambda x: order[x["level"]]):
            it = QListWidgetItem(f"{icons[i['level']]}  [{i['area']}]  {i['msg']}")
            lvl = {"error": "error", "warning": "warn", "info": "info"}[i["level"]]
            it.setBackground(QColor(TONES[lvl][0]))
            it.setForeground(QColor(TONES[lvl][1]))
            self.issues.addItem(it)
        if not r.issues:
            it = QListWidgetItem("\u2714  No findings - all checks passed.")
            it.setBackground(QColor(TONES["ok"][0]))
            it.setForeground(QColor(TONES["ok"][1]))
            self.issues.addItem(it)


# ---- 9. Reports and exports --------------------------------------------------------------------------
def safe_name(s: str) -> str:
    return re.sub(r"[^\w.\- ]+", "", s).strip().replace(" ", "_") or "report"


def export_coef_excel(path: str, model: ReportModel) -> None:
    t = model.sections[0].tables[0]
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame(t.rows, columns=t.header).to_excel(
            xw, sheet_name="Coefficient comparison", index=False)
        pd.DataFrame({"Template observations": TEMPLATE_NOTES}).to_excel(
            xw, sheet_name="Template observations", index=False)
        for name, widths in (("Coefficient comparison", (24, 10, 11, 12, 10, 34, 62)),
                             ("Template observations", (140,))):
            ws = xw.sheets[name]
            for col, w in zip("ABCDEFG", widths):
                ws.column_dimensions[col].width = w


class ReportsPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Reports and Exports",
                         "Excel (with live formulas), Word and PDF reports, plus the coefficient "
                         "comparison report.")
        self.warn = Banner()
        self.v.addWidget(self.warn)
        box = QGroupBox("Output folder")
        h = QHBoxLayout(box)
        self.folder = QLineEdit(str(Path.home() / "Documents" / "Solvency Reports"))
        bb = button("Browse...", "ghost")
        bb.clicked.connect(self._browse)
        h.addWidget(self.folder, 1)
        h.addWidget(bb)
        self.v.addWidget(box)
        for kind, title, sub in (
                ("full", "Full solvency report", "Premium, claims, net assets, IFRS 17, capital, "
                 "Article 144 status, coefficient basis, findings and sign-off."),
                ("coef", "Coefficient comparison report", "Template vs Article 141 vs Custom, "
                 "with the classification notes and template observations.")):
            g = QGroupBox(title)
            lay = QHBoxLayout(g)
            lab = QLabel(sub)
            lab.setWordWrap(True)
            lay.addWidget(lab, 1)
            for ext, text, k in (("xlsx", "Excel", "mint"), ("docx", "Word", "lav"), ("pdf", "PDF", "")):
                b = button(f"\U0001f4c4 {text}", k)
                b.clicked.connect(lambda _=False, kd=kind, e=ext: self.export(kd, e))
                lay.addWidget(b)
            self.v.addWidget(g)
        ba = button("Export everything (6 files)", "mint")
        ba.clicked.connect(self._all)
        self.v.addWidget(ba, 0, Qt.AlignmentFlag.AlignLeft)
        self.v.addWidget(section_label("Recent exports (double-click to open)"))
        self.recent = QListWidget()
        self.recent.setMinimumHeight(130)
        self.recent.itemDoubleClicked.connect(self._open)
        self.v.addWidget(self.recent)
        self.finish()

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Choose output folder", self.folder.text())
        if d:
            self.folder.setText(d)

    def _open(self, item):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(item.data(Qt.ItemDataRole.UserRole)))

    def refresh(self) -> None:
        r = self.ctx.result
        notes = []
        if any("not been confirmed" in i["msg"] for i in r.issues):
            notes.append("Claims periods are not confirmed - reports will be marked DRAFT.")
        if r.compliance["status"] == "DISCREPANCY":
            notes.append("Active coefficients differ from Article 141 - reports will say so.")
        ne = sum(i["level"] == "error" for i in r.issues)
        if ne:
            notes.append(f"{ne} validation error(s) will be listed in the report.")
        self.warn.set("  ".join(notes), "warn")

    def _all(self):
        for kind in ("full", "coef"):
            for ext in ("xlsx", "docx", "pdf"):
                if not self.export(kind, ext, quiet=True):
                    return
        self.ctx.toast("ok", f"All reports saved to {self.folder.text()}")

    def export(self, kind: str, ext: str, quiet: bool = False) -> bool:
        import tempfile
        ctx = self.ctx
        c, r = ctx.company, ctx.result
        folder = Path(self.folder.text())
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            ctx.toast("error", f"Cannot create the output folder: {exc}")
            return False
        stem = safe_name(f"{'Solvency_Report' if kind == 'full' else 'Coefficient_Comparison'}"
                         f"_{c.company_name or 'Company'}_{c.reporting_date}")
        path = str(folder / f"{stem}.{ext}")
        try:
            if kind == "full" and ext == "xlsx":
                export_full_excel(path, c, ctx.inp, ctx.settings, r, ctx.coef_sets)
            else:
                chart = None
                if kind == "full":
                    chart = str(Path(tempfile.gettempdir()) / f"{stem}_chart.png")
                    save_report_chart(r, chart)
                    model = build_full_report(c, ctx.inp, ctx.settings, r, ctx.coef_sets, chart)
                else:
                    model = build_coef_report(c, ctx.inp, ctx.settings, r, ctx.coef_sets)
                if ext == "xlsx":
                    export_coef_excel(path, model)
                elif ext == "docx":
                    export_word(path, model)
                else:
                    export_pdf(path, model)
        except ImportError as exc:
            ctx.toast("error", f"A required library is missing ({exc.name}). "
                               "Install it with: pip install -r requirements.txt")
            return False
        except PermissionError:
            ctx.toast("error", f"Cannot write {os.path.basename(path)} - is it open in another "
                               "program?")
            return False
        except Exception as exc:
            ctx.toast("error", f"Export failed: {exc}")
            return False
        ctx.audit("export", os.path.basename(path), "coef_set", "", ctx.settings.active_set,
                  path)
        it = QListWidgetItem(f"{dt.datetime.now():%H:%M}   {path}")
        it.setData(Qt.ItemDataRole.UserRole, path)
        self.recent.insertItem(0, it)
        if not quiet:
            ctx.toast("ok", f"Saved {os.path.basename(path)}")
        return True


# ---- 10. Settings and audit trail --------------------------------------------------------------------
class SettingsPage(Page):
    def __init__(self, ctx):
        super().__init__(ctx, "Settings and Audit Trail",
                         "Coefficient configuration, general settings and the change log.")
        self.tabs = QTabWidget()
        self.v.addWidget(self.tabs)
        self._build_coef()
        self._build_general()
        self._build_audit()
        self.tabs.currentChanged.connect(lambda i: self._fill_audit() if i == 2 else None)
        self.finish()

    # -- coefficients
    def _build_coef(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setSpacing(12)
        self.cbanner = Banner()
        v.addWidget(self.cbanner)
        row = QHBoxLayout()
        row.addWidget(QLabel("Active coefficient set:"))
        self.active = QComboBox()
        for k in (SET_TEMPLATE, SET_ART141, SET_CUSTOM):
            self.active.addItem(SET_LABELS[k], k)
        self.active.currentIndexChanged.connect(self._active_changed)
        row.addWidget(self.active)
        self.lockbtn = button("\U0001f512 Unlock editing (PIN)", "lav")
        self.lockbtn.clicked.connect(self._toggle_lock)
        bc = button("Copy Article 141 \u2192 Custom", "ghost")
        bc.clicked.connect(lambda: self._copy_to_custom(SET_ART141))
        br = button("Reset Custom to template", "ghost")
        br.clicked.connect(lambda: self._copy_to_custom(SET_TEMPLATE))
        bp = button("Change PIN", "ghost")
        bp.clicked.connect(self._change_pin)
        for x in (self.lockbtn, bc, br, bp):
            row.addWidget(x)
        row.addStretch(1)
        v.addLayout(row)
        heads = ["Line of business", "Premium\nTemplate", "Premium\nArt. 141", "Premium\nCustom (%)",
                 "Premium\nTemplate vs Art. 141", "Claims\nTemplate", "Claims\nArt. 141",
                 "Claims\nCustom (%)", "Claims\nTemplate vs Art. 141", "Article 141 basis"]
        kinds = ["label", "pct", "pct", "pct_input", "label", "pct", "pct", "pct_input", "label",
                 "label"]
        self.cg = Grid(heads, kinds, N_ROWS, stretch=False, min_col=80)
        for c, wd in enumerate((170, 72, 72, 86, 130, 72, 72, 86, 130, 330)):
            self.cg.setColumnWidth(c, wd)
        self.cg.horizontalHeader().setFixedHeight(52)
        self.cg.verticalHeader().setDefaultSectionSize(64)
        self.cg.edited.connect(self._coef_edited)
        self.cg.invalid.connect(lambda m: self.ctx.toast("error", m))
        for r in range(N_ROWS):
            self.cg.setRowHeight(r, 64)
        self.cg.fit_height()
        v.addWidget(self.cg)
        note = QLabel("The template coefficients are retained as the default. The Article 141 "
                      "set and the template set are read-only; only the Custom set can be edited "
                      "(authorised users, PIN-protected, every change is logged). Enter "
                      "percentages as 30 or 30%.")
        note.setWordWrap(True)
        note.setObjectName("PageSub")
        v.addWidget(note)
        self.tabs.addTab(w, "Coefficients")

    def _active_changed(self):
        if getattr(self, "_loading", False):
            return
        new = self.active.currentData()
        old = self.ctx.settings.active_set
        if new != old:
            self.ctx.settings.active_set = new
            self.ctx.audit("active_coefficient_set_changed", "coefficients", "active_set", old, new)
            self.ctx.changed()
            self.ctx.toast("info", f"Now calculating with: {SET_LABELS[new]}")

    def _toggle_lock(self):
        if self.ctx.unlocked:
            self.ctx.unlocked = False
            self.ctx.audit("coefficients_locked", "coefficients")
            self.ctx.toast("info", "Coefficient editing locked.")
        else:
            self.ctx.unlock(self)
        self.refresh()

    def _change_pin(self):
        rec = self.ctx.db.get("coef_pin")
        if rec:
            pin, ok = QInputDialog.getText(self, "Change PIN", "Current PIN:",
                                           QLineEdit.EchoMode.Password)
            if not ok or not verify_pin(pin, rec["salt"], rec["hash"]):
                self.ctx.toast("error", "Incorrect PIN.")
                return
        new, ok = QInputDialog.getText(self, "Change PIN", "New PIN (at least 4 characters):",
                                       QLineEdit.EchoMode.Password)
        if not ok or len(new) < 4:
            self.ctx.toast("error", "PIN not changed.")
            return
        salt, h = hash_pin(new)
        self.ctx.db.set("coef_pin", {"salt": salt, "hash": h})
        self.ctx.audit("pin_changed", "coefficients")
        self.ctx.toast("ok", "PIN changed.")

    def _copy_to_custom(self, src: str):
        if not self.ctx.unlock(self):
            return
        old = copy.deepcopy(self.ctx.coef_sets[SET_CUSTOM])
        self.ctx.coef_sets[SET_CUSTOM] = copy.deepcopy(self.ctx.coef_sets[src])
        self.ctx.db.save_custom_coefs(self.ctx.coef_sets[SET_CUSTOM])
        self.ctx.audit("custom_set_replaced", "CUSTOM", "all", json.dumps(old), json.dumps(
            self.ctx.coef_sets[SET_CUSTOM]), f"copied from {src}")
        self.ctx.changed()
        self.ctx.toast("ok", f"Custom set replaced with {SET_LABELS[src]}.")

    def _coef_edited(self, r, c, v):
        method = "premium" if c == 3 else "claims"
        if not self.ctx.unlocked:
            self.ctx.toast("error", "Coefficient editing is locked - unlock with the PIN first.")
            self.refresh()
            return
        old = self.ctx.coef_sets[SET_CUSTOM][method][r]
        if v < 0 or v > 1:
            self.ctx.toast("error", "A coefficient must be between 0% and 100%.")
            self.refresh()
            return
        self.ctx.coef_sets[SET_CUSTOM][method][r] = v
        self.ctx.db.save_custom_coefs(self.ctx.coef_sets[SET_CUSTOM])
        name = self.ctx.inp.lob_names[r] or "(spare line)"
        self.ctx.audit("coefficient_changed", "CUSTOM", f"{name} / {method}", fmt_pct(old, 2),
                       fmt_pct(v, 2))
        self.ctx.changed()
        self.ctx.toast("ok", f"{name} {method} coefficient set to {fmt_pct(v, 2)} (Custom set).")

    # -- general
    def _build_general(self):
        w = QWidget()
        v = QVBoxLayout(w)
        box = QGroupBox("General")
        f = QFormLayout(box)
        self.user = QLineEdit()
        self.user.setPlaceholderText("Name recorded in the audit trail")
        self.user.editingFinished.connect(self._user_changed)
        f.addRow("User name (audit trail)", self.user)
        dbp = QLineEdit(str(self.ctx.db.path))
        dbp.setReadOnly(True)
        f.addRow("Database file", dbp)
        f.addRow("Reinsurance deduction cap", QLabel("50% (fixed by Article 141 and the template)"))
        f.addRow("Version", QLabel(f"{APP_NAME}  v{APP_VERSION}"))
        v.addWidget(box)
        br = button("Reset current figures (keeps company, saved periods, coefficients, audit)",
                    "danger")
        br.clicked.connect(self._reset)
        v.addWidget(br, 0, Qt.AlignmentFlag.AlignLeft)
        v.addStretch(1)
        self.tabs.addTab(w, "General")

    def _user_changed(self):
        old = self.ctx.settings.user_name
        new = self.user.text().strip()
        if new != old:
            self.ctx.settings.user_name = new
            self.ctx.audit("setting_changed", "settings", "user_name", old, new)
            self.ctx.changed()

    def _reset(self):
        if QMessageBox.question(self, "Reset figures", "Clear ALL entered figures for the current "
                                "period? (Save the period first if you need it.)") != \
                QMessageBox.StandardButton.Yes:
            return
        names = list(self.ctx.inp.lob_names)
        self.ctx.inp = Inputs()
        self.ctx.inp.lob_names = names
        self.ctx.audit("figures_reset", "inputs")
        self.ctx.loaded()
        self.ctx.toast("ok", "All figures cleared.")

    # -- audit
    def _build_audit(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.afilter = QLineEdit()
        self.afilter.setPlaceholderText("Filter by action, entity, field, user or detail...")
        self.afilter.textChanged.connect(self._fill_audit)
        bx = button("Export CSV", "mint")
        bx.clicked.connect(self._export_audit)
        row.addWidget(self.afilter, 1)
        row.addWidget(bx)
        v.addLayout(row)
        self.at = QTableWidget(0, 7)
        self.at.setHorizontalHeaderLabels(["Time", "User", "Action", "Entity", "Field", "Old",
                                           "New"])
        self.at.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.at.setAlternatingRowColors(True)
        self.at.verticalHeader().setVisible(False)
        hh = self.at.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for c, wd in enumerate((150, 110, 200, 220, 200, 130, 130)):
            self.at.setColumnWidth(c, wd)
        self.at.setMinimumHeight(420)
        v.addWidget(self.at)
        self.tabs.addTab(w, "Audit trail")

    def _fill_audit(self, *_):
        rows = self.ctx.db.audit_rows(self.afilter.text().strip(), 500)
        self.at.setRowCount(len(rows))
        for r, d in enumerate(rows):
            for c, k in enumerate(("ts", "user", "action", "entity", "field", "old_value",
                                   "new_value")):
                it = QTableWidgetItem(str(d[k])[:120])
                it.setToolTip(str(d["detail"] or d[k]))
                self.at.setItem(r, c, it)

    def _export_audit(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export audit trail", "audit_trail.csv",
                                              "CSV (*.csv)")
        if not path:
            return
        rows = self.ctx.db.audit_rows("", 1_000_000)
        pd.DataFrame(rows).to_csv(path, index=False, quoting=csv.QUOTE_ALL)
        self.ctx.toast("ok", f"Audit trail exported ({len(rows)} entries).")

    # -- refresh
    def load_inputs(self) -> None:
        self._loading = True
        self.active.setCurrentIndex(max(0, self.active.findData(self.ctx.settings.active_set)))
        self.user.setText(self.ctx.settings.user_name)
        self._loading = False

    def refresh(self) -> None:
        ctx = self.ctx
        self._loading = True
        self.active.setCurrentIndex(max(0, self.active.findData(ctx.settings.active_set)))
        self._loading = False
        self.lockbtn.setText("\U0001f513 Lock editing" if ctx.unlocked else
                             "\U0001f512 Unlock editing (PIN)")
        tpl, art, cus = (ctx.coef_sets[k] for k in (SET_TEMPLATE, SET_ART141, SET_CUSTOM))
        nd = 0
        for i in range(N_ROWS):
            self.cg.put(i, 0, ctx.inp.lob_names[i] or "(spare line)")
            for m, base in (("premium", 1), ("claims", 5)):
                a, b, c_ = _f(tpl[m][i]), _f(art[m][i]), _f(cus[m][i])
                self.cg.put(i, base, a)
                self.cg.put(i, base + 1, b)
                self.cg.put(i, base + 2, c_)
                diff = abs(a - b) > 1e-9
                relevant = i in active_rows(ctx.inp)
                nd += diff and relevant
                conf = NEEDS_CONFIRMATION.get(i) == m
                if SHOW_DISCREPANCIES:
                    text = ("DISCREPANCY" if diff else "MATCH") + (
                        "  \u2691 interpretation" if conf else "")
                    self.cg.put(i, base + 3, text)
                    self.cg.tint(i, base + 3, PASTEL["amber"] if diff else
                                 ("#FFF8E1" if conf else "#E6F6EE"),
                                 BASIS[i][2] if conf or diff else "")
                    self.cg.tint(i, base + 2, "#FFF1D6" if abs(c_ - b) > 1e-9 else None)
                else:
                    self.cg.put(i, base + 3, "")
                self.cg.make_editable(i, base + 2, ctx.unlocked and relevant is not None)
            self.cg.put(i, 9, f"Premium: {BASIS[i][0]}\nClaims: {BASIS[i][1]}")
            self.cg.item(i, 9).setToolTip(BASIS[i][2] if SHOW_DISCREPANCIES else "")
        if SHOW_DISCREPANCIES:
            self.cbanner.set(
                f"Template vs Article 141: {nd} coefficient difference(s) on the lines in use. "
                "Highlighted rows need a decision - a template-based calculation is not presented "
                "as Article 141 compliant until they are resolved.", "warn" if nd else "ok")
        else:
            self.cbanner.set("Template coefficients are applied. The Article 141 and Custom "
                             "sets are shown for reference.", "ok")
        if self.tabs.currentIndex() == 2:
            self._fill_audit()


# ---- main window ---------------------------------------------------------------------------------------
class MainWindow(QMainWindow):
    NAV = [("Dashboard", "\U0001f3e0", DashboardPage),
           ("Company Information", "\U0001f3e2", CompanyPage),
           ("Premium Method", "\U0001f4b0", PremiumPage),
           ("Claims Method", "\U0001f4c9", ClaimsPage),
           ("Net Assets and Liabilities", "\u2696\ufe0f", NetAssetsPage),
           ("IFRS 17 Breakup", "\U0001f4d1", IFRSPage),
           ("Investment Risk and Capital", "\U0001f4c8", CapitalPage),
           ("Solvency Assessment", "\U0001f6e1\ufe0f", SolvencyPage),
           ("Reports and Exports", "\U0001f4e4", ReportsPage),
           ("Settings and Audit Trail", "\u2699\ufe0f", SettingsPage)]

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(APP_NAME)
        self.resize(1520, 920)
        self.setMinimumSize(1120, 700)
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(285)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(14, 18, 14, 14)
        sv.setSpacing(4)
        logo = QLabel("\U0001f6e1\ufe0f  Solvency")
        logo.setObjectName("Logo")
        sub = QLabel("Kuwait insurance - general business")
        sub.setObjectName("LogoSub")
        sv.addWidget(logo)
        sv.addWidget(sub)
        sv.addSpacing(14)
        self.stack = QStackedWidget()
        self.pages = []
        self.navbtns = []
        for n, (title, icon, cls) in enumerate(self.NAV):
            b = QPushButton(f"{icon}   {title}")
            b.setObjectName("Nav")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=n: self.go(i))
            sv.addWidget(b)
            self.navbtns.append(b)
            page = cls(ctx)
            self.pages.append(page)
            self.stack.addWidget(page)
        sv.addStretch(1)
        ver = QLabel(f"v{APP_VERSION}  -  works offline")
        ver.setObjectName("LogoSub")
        sv.addWidget(ver)
        outer.addWidget(side)
        right = QVBoxLayout()
        right.setSpacing(0)
        top = QFrame()
        top.setObjectName("TopBar")
        top.setFixedHeight(52)
        th = QHBoxLayout(top)
        th.setContentsMargins(24, 0, 24, 0)
        self.t_company = QLabel()
        self.t_company.setStyleSheet("font-weight:700;")
        self.t_period = QLabel()
        self.t_set = QLabel()
        self.t_set.setObjectName("Chip")
        self.t_ratio = QLabel()
        self.t_ratio.setObjectName("Chip")
        th.addWidget(self.t_company)
        th.addWidget(self.t_period)
        th.addStretch(1)
        th.addWidget(self.t_set)
        th.addWidget(self.t_ratio)
        right.addWidget(top)
        right.addWidget(self.stack, 1)
        outer.addLayout(right, 1)
        self.toast = Toast(root)
        ctx.notify.connect(self.toast.show_msg)
        ctx.result_changed.connect(self._on_result)
        ctx.data_loaded.connect(self._on_loaded)
        self.stack.currentChanged.connect(self._page_shown)
        self.go(0)
        self._top()

    def go(self, i: int) -> None:
        for n, b in enumerate(self.navbtns):
            b.setChecked(n == i)
        self.stack.setCurrentIndex(i)

    def _page_shown(self, i: int) -> None:
        p = self.pages[i]
        p.load_inputs()
        p.refresh()

    def _on_result(self) -> None:
        self.pages[self.stack.currentIndex()].refresh()
        self._top()

    def _on_loaded(self) -> None:
        for p in self.pages:
            p.load_inputs()

    def _top(self) -> None:
        c, r = self.ctx.company, self.ctx.result
        self.t_company.setText(c.company_name or "No company name set")
        self.t_period.setText(f"   {c.reporting_period}  |  {c.reporting_date}  |  {c.currency}")
        self.t_set.setText(SET_LABELS[r.coef_set].split(" (")[0].replace(" coefficients", ""))
        self.t_set.setStyleSheet(f"background:{PASTEL['amber'] if r.compliance['status'] == 'DISCREPANCY' else PASTEL['mint']};")
        self.t_ratio.setText(f"Solvency ratio {fmt_pct(r.capital['ratio'])}")
        lvl = {"ok": PASTEL["mint"], "warn": PASTEL["amber"], "error": PASTEL["red"],
               "info": PASTEL["lav"]}[r.art144["level"]]
        self.t_ratio.setStyleSheet(f"background:{lvl};")

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self.toast.place()

    def closeEvent(self, e) -> None:
        self.ctx.autosave()
        self.ctx.db.close()
        super().closeEvent(e)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(build_style())
    f = QFont("Segoe UI", 10)
    app.setFont(f)
    ctx = AppContext(Database())
    win = MainWindow(ctx)
    win.show()
    return app.exec()



# =====================================================================================
# 8. TESTS  -  run with:  pytest solvency_calculator.py
#    (pure engine / import / export tests; no display is needed)
# =====================================================================================
try:                                     # pytest is only needed for the test-suite
    import pytest
except ImportError:                      # the application itself does not need it
    pytest = None


def _sample_inputs() -> Inputs:
    inp = Inputs()
    inp.gwp = [1000.0, 500.0, 2000.0, 100.0, 800.0, 0.0, 1500.0, 3000.0, 4000.0, 0.0]
    inp.ri_wp = [800.0, 100.0, 300.0, 0.0, 200.0, 0.0, 1500.0, 500.0, 0.0, 0.0]
    for i in range(N_ROWS):
        inp.claims_gross[i] = [100.0 * (i + 1), 200.0 * (i + 1), 300.0 * (i + 1)]
        inp.claims_ri[i] = [50.0 * (i + 1), 0.0, 400.0 * (i + 1)]
    inp.assets = {"a1": 100.0, "a2": 50.0, "a3": 5000.0, "a4": 400.0, "a5": 300.0, "a6": 250.0}
    inp.liabilities = {"l1": 2000.0, "l2": 300.0, "l3": 450.0}
    return inp


def test_premium_cap_and_requirement():
    inp = Inputs()
    inp.gwp[0], inp.ri_wp[0] = 1000.0, 800.0          # RI above 50% cap -> deduct only 500
    inp.gwp[2], inp.ri_wp[2] = 1000.0, 300.0          # RI below cap -> deduct 300
    p = calc_premium(inp, default_coef_sets()[SET_TEMPLATE])
    eng, fire = p["rows"][0], p["rows"][2]
    assert eng["net"] == 200.0 and eng["ri_deducted"] == 500.0 and eng["adjusted"] == 500.0
    assert eng["capped"] and abs(eng["required"] - 150.0) < 1e-9          # 500 x 30%
    assert fire["adjusted"] == 700.0 and abs(fire["required"] - 112.0) < 1e-9   # 700 x 16%
    assert abs(p["totals"]["required"] - 262.0) < 1e-9


def test_claims_three_year_average_and_cap():
    inp = Inputs()
    inp.claims_gross[0] = [300.0, 600.0, 900.0]       # avg 600
    inp.claims_ri[0] = [900.0, 900.0, 900.0]          # avg 900 > cap 300
    c = calc_claims(inp, default_coef_sets()[SET_TEMPLATE])["rows"][0]
    assert c["avg_gross"] == 600.0 and c["avg_ri"] == 900.0 and c["cap"] == 300.0
    assert c["adjusted"] == 300.0 and abs(c["required"] - 90.0) < 1e-9        # 300 x 30%
    assert c["net"] == -300.0 and c["capped"]


def test_assets_liabilities_and_non_real_option():
    inp = _sample_inputs()
    inp.non_real[0] = ["Software", 100.0]
    a = calc_assets_liabilities(inp, Settings())
    assert a["total_assets"] == 6100.0 and a["total_liabilities"] == 2750.0
    assert a["net_assets"] == 3350.0 and a["net_for_solvency"] == 3350.0
    b = calc_assets_liabilities(inp, Settings(deduct_non_real=True))
    assert b["net_for_solvency"] == 3250.0


def test_ifrs_template_formulas_and_reconciliation():
    inp = Inputs()
    g = inp.ifrs["g_lrc"]
    g.update(upr=1000, dac=200, bad_debts=10, prem_rec=50, prem_pay=30, ecl=5, loss_comp=20)
    assert ifrs_total("g_lrc", g) == 1000 - 200 + 10 - 50 + 30 + 5 + 20
    lic = inp.ifrs["g_lic"]
    lic.update(oslr=500, ibnr=100, ulae=20, enid=10, discounting=-40, risk_adj=30,
               claims_pay=5, claims_rec=15)
    assert ifrs_total("g_lic", lic) == 500 + 100 + 20 + 10 - 40 + 30 + 5 - 15   # discounting added
    f = calc_ifrs(inp)
    inp.liabilities["l1"] = f["net_insurance_liabilities"]       # ties to ledger
    assert calc_ifrs(inp)["status"] == "ok"
    inp.liabilities["l1"] += 1.0
    assert calc_ifrs(inp)["status"] == "mismatch"


def test_capital_build_up_and_additional_modes():
    inp = Inputs()
    inp.s1, inp.bcar, inp.investment_risk, inp.additional_capital = 400.0, 300.0, 50.0, 25.0
    c = calc_capital(inp, Settings(additional_mode="add_to_s"), 500.0, 700.0, 0.0, 2000.0)
    assert c["y"] == 700.0 and c["z"] == 750.0 and c["s"] == 775.0 and c["binding"] == "Z"
    assert abs(c["ratio"] - 2000 / 775) < 1e-12
    assert calc_capital(inp, Settings(additional_mode="memo"), 500, 700, 0, 2000)["s"] == 750.0
    inp.s1 = 900.0                                   # S1 is ignored for a foreign branch
    assert calc_capital(inp, Settings(additional_mode="add_to_z"), 500, 700, 0, 2000)["s"] == 775.0
    inp.bcar = 900.0
    assert calc_capital(inp, Settings(additional_mode="add_to_z"), 500, 700, 0, 2000)["s"] == 900.0
    assert calc_capital(inp, Settings(additional_mode="add_to_s"), 500, 700, 0, 2000)["s"] == 925.0
    assert calc_capital(inp, Settings(), 500, 700, 0, 2000)["s1"] == 0.0
    assert calc_capital(Inputs(), Settings(), 0, 0, 0, 10.0)["ratio"] is None


def test_life_block_disabled_by_default_and_formulae():
    inp = Inputs()
    inp.life = [[1000.0, 2000.0], [1000.0, 100.0], [10000.0, 0.0]]
    assert calc_life(inp)["total"] == 0.0                         # disabled
    inp.life_enabled = True
    life = calc_life(inp)
    assert abs(life["rows"][0]["required"] - 500 * 0.001) < 1e-9
    assert abs(life["rows"][1]["required"] - 900 * 0.003) < 1e-9
    assert abs(life["rows"][2]["required"] - 10000 * 0.05) < 1e-9


def test_article_144_bands():
    assert classify_article_144(None)["band"] == 0
    assert classify_article_144(1.0)["band"] == 0 and classify_article_144(2.5)["level"] == "ok"
    assert classify_article_144(0.99)["band"] == 1 and classify_article_144(0.75)["band"] == 1
    assert classify_article_144(0.7499)["band"] == 2 and classify_article_144(0.50)["band"] == 2
    assert classify_article_144(0.4999)["band"] == 3 and classify_article_144(0.25)["band"] == 3
    assert classify_article_144(0.2499)["band"] == 4 and classify_article_144(-1.0)["band"] == 4


def test_template_vs_article_141_differences_are_flagged():
    sets = default_coef_sets()
    rows = compare_coef_sets(sets[SET_ART141], sets[SET_TEMPLATE], LOBS + [""])
    diffs = {(r["name"], r["method"]) for r in rows if r["status"] == "DISCREPANCY"}
    assert diffs == {("MISCELLANEOUS", "claims"), ("MOTOR TPL", "claims")}
    inp = Inputs()
    comp = coef_compliance(inp, SET_TEMPLATE, sets, strict=True)
    assert comp["status"] == "DISCREPANCY" and "NOT confirmed" in comp["text"]
    assert coef_compliance(inp, SET_ART141, sets, strict=True)["status"] == "MATCH"
    assert coef_compliance(inp, SET_TEMPLATE, sets)["status"] == "MATCH"   # default: no flags
    sets[SET_CUSTOM]["claims"][6] = 0.30
    assert coef_compliance(inp, SET_CUSTOM, sets, strict=True)["diffs"][0]["name"] == "MOTOR TPL"


def test_validation_messages():
    inp = _sample_inputs()
    st, cs = Settings(), default_coef_sets()
    res = run_all(inp, st, cs, Company(company_name="X", reporting_date="2025-09-30"))
    msgs = " | ".join(i["msg"] for i in res.issues)
    assert "not been confirmed" in msgs and "NOT confirmed as Article 141" not in msgs
    inp.claims_confirmed = True
    inp.investment_risk = 10.0                                     # no source reference
    res = run_all(inp, st, cs, Company(company_name="X", reporting_date="2025-09-30"))
    msgs = " | ".join(i["msg"] for i in res.issues)
    assert "not been confirmed" not in msgs and "source / methodology reference" in msgs
    inp.assets["a3"] = -99999.0
    assert any("negative" in i["msg"].lower() for i in
               run_all(inp, st, cs).issues if i["area"] == "Net assets")


def test_parse_and_format_numbers():
    assert parse_num("1,234.5") == 1234.5 and parse_num("(1,000)") == -1000.0
    assert parse_num("") == 0.0 and parse_num("250-") == -250.0 and parse_num("30%") == 0.3
    with pytest.raises(ValueError):
        parse_num("abc")
    assert fmt(1234.5) == "1,234.500" and fmt(-5, paren=True) == "(5.000)"
    assert fmt(-0.0001) == "0.000" and fmt_pct(0.1234) == "12.34%" and fmt_pct(None) == "n/a"


def test_period_helpers():
    d = dt.date(2025, 9, 30)
    assert period_label(d, "Quarterly") == "Q3 2025" and period_label(d, "Annual") == "FY 2025"
    assert next_period_date(d, "Quarterly") == dt.date(2025, 12, 31)
    assert next_period_date(dt.date(2025, 12, 31), "Quarterly") == dt.date(2026, 3, 31)
    assert claims_year_labels(d) == ["Q4-2022 to Q3-2023", "Q4-2023 to Q3-2024",
                                     "Q4-2024 to Q3-2025"]


def test_pin_hashing():
    salt, h = hash_pin("1234")
    assert verify_pin("1234", salt, h) and not verify_pin("1235", salt, h)


def test_database_roundtrip(tmp_path):
    db = Database(tmp_path / "t.db")
    db.audit("me", "coefficient_changed", "CUSTOM", "MARINE / claims", "30%", "35%")
    assert db.audit_rows("coefficient")[0]["new_value"] == "35%"
    custom = default_coef_sets()[SET_CUSTOM]
    custom["claims"][8] = 0.35
    db.save_custom_coefs(custom)
    assert db.load_custom_coefs()["claims"][8] == 0.35
    db.save_period("2025-09-30  Q3 2025", "2025-09-30", {"a": 1})
    assert db.load_period("2025-09-30  Q3 2025") == {"a": 1}
    db.save_snapshot("p1", "2025-06-30", SET_TEMPLATE, 100.0, 80.0, 1.25)
    assert db.previous_snapshot("2025-09-30")["ratio"] == 1.25
    assert db.previous_snapshot("2025-06-30") is None
    db.close()


def test_payload_roundtrip_keeps_defaults_for_old_files():
    inp = _sample_inputs()
    back = from_dict(Inputs, json.loads(json.dumps(asdict(inp))))
    assert back.gwp == inp.gwp and back.ifrs == inp.ifrs
    partial = from_dict(Inputs, {"gwp": [1.0]})                      # short list is padded
    assert len(partial.gwp) == N_ROWS and partial.lob_names[0] == "ENGINEERING"


def _make_template_like(path):
    import openpyxl
    wb = openpyxl.Workbook()
    p = wb.active
    p.title = "Premium Non-Life"
    for k, name in enumerate(LOBS):
        p.cell(6 + k, 2, name)
        p.cell(6 + k, 6, 1000.0 * (k + 1))
        p.cell(6 + k, 9, 100.0 * (k + 1))
    p.cell(15, 2, "Credit Guarantee")                    # unknown line -> spare row
    p.cell(15, 6, 77.0)
    c = wb.create_sheet("Claims Non-Life")
    for k, name in enumerate(LOBS):
        c.cell(5 + k, 2, name)
        for y in range(3):
            c.cell(5 + k, 8 + y, 10.0 * (k + 1) * (y + 1))
            c.cell(5 + k, 13 + y, 1.0 * (k + 1))
    e = wb.create_sheet("Equity and A&L")
    for r, v in zip((4, 5, 6, 7, 8, 9, 12, 13, 14), (1, 2, 3, 4, 5, 6, 7, 8, 9)):
        e.cell(r, 4, float(v))
    e["G3"], e["H3"] = "Software", 123.0
    i = wb.create_sheet("IFRS 17 Breakup")
    i["D4"], i["H4"], i["D19"] = 11.0, 22.0, -3.0
    s = wb.create_sheet("Solvency")
    s["B69"], s["C69"], s["D98"], s["D100"], s["D101"] = 9.0, 1.0, 5.0, 6.0, 7.0
    for k in range(9):
        s.cell(5 + k, 6, 0.3)
        s.cell(53 + k, 6, 0.3)
    wb.save(path)


def test_import_from_template_layout(tmp_path):
    f = tmp_path / "t.xlsx"
    _make_template_like(str(f))
    rep = read_template_workbook(str(f))
    inp = Inputs()
    lines = apply_import(inp, rep, {"premium", "claims", "equity", "ifrs", "capital"})
    assert len(lines) == 5 and inp.lob_names[9] == "Credit Guarantee" and inp.gwp[9] == 77.0
    assert inp.gwp[2] == 3000.0 and inp.ri_wp[2] == 300.0
    assert inp.claims_gross[1] == [20.0, 40.0, 60.0] and inp.claims_ri[1] == [2.0] * 3
    assert inp.assets["a3"] == 3.0 and inp.liabilities["l2"] == 8.0
    assert inp.non_real[0] == ["Software", 123.0]
    assert inp.ifrs["g_lrc"]["upr"] == 11.0 and inp.ifrs["r_lrc"]["upr"] == 22.0
    assert inp.ifrs["g_lic"]["discounting"] == -3.0
    assert (inp.investment_risk, inp.s1, inp.bcar) == (5.0, 0.0, 7.0)   # S1 not imported
    assert inp.life[0] == [9.0, 1.0] and not inp.life_enabled and not inp.claims_confirmed
    assert rep.coefs["claims"][2] == 0.3                             # workbook coefficients read


def test_import_missing_sheets_gives_warnings(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.title = "Other"
    wb.save(tmp_path / "x.xlsx")
    rep = read_template_workbook(str(tmp_path / "x.xlsx"))
    assert not rep.sections and len(rep.warnings) == 5


def _libreoffice_recalc(src: Path, outdir: Path) -> Path:
    import shutil
    import subprocess
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        pytest.skip("LibreOffice not available")
    subprocess.run([exe, "--headless", "--calc", "--convert-to", "xlsx", "--outdir",
                    str(outdir), str(src)], capture_output=True, timeout=180, check=True)
    return outdir / (src.stem + ".xlsx")


def test_excel_export_formulas_match_engine(tmp_path):
    for mode in ("add_to_s", "add_to_z", "memo"):
        _check_export(tmp_path / mode, mode)


def _check_export(tmp_path, mode):
    import openpyxl
    tmp_path.mkdir(parents=True, exist_ok=True)
    inp = _sample_inputs()
    inp.life_enabled = True
    inp.life = [[1000.0, 100.0], [2000.0, 0.0], [5000.0, 6000.0]]
    inp.investment_risk, inp.s1, inp.bcar, inp.additional_capital = 20.0, 30.0, 40.0, 75.0
    inp.claims_confirmed = True
    st, cs = Settings(additional_mode=mode), default_coef_sets()
    co = Company(company_name="Test Co", reporting_date="2025-09-30")
    res = run_all(inp, st, cs, co)
    f = tmp_path / "out.xlsx"
    export_full_excel(str(f), co, inp, st, res, cs)
    wb = openpyxl.load_workbook(f)
    assert wb.sheetnames[0] == "Summary" and "Coefficients Applied" in wb.sheetnames
    assert str(wb["Solvency"]["C14"].value).startswith("=")           # live formulas
    calc = openpyxl.load_workbook(_libreoffice_recalc(f, tmp_path / "lo"), data_only=True)
    sv, c = calc["Solvency"], res.capital
    for cell, key in (("C5", "x"), ("C6", "s2"), ("C7", "s3"), ("C8", "y"), ("C9", "s4"),
                      ("C11", "z"), ("C14", "s"), ("C15", "surplus"), ("C16", "ratio")):
        assert abs(sv[cell].value - c[key]) < 1e-6, (cell, sv[cell].value, c[key])


def test_word_and_pdf_reports_build(tmp_path):
    pytest.importorskip("docx")
    pytest.importorskip("reportlab")
    inp = _sample_inputs()
    st, cs = Settings(), default_coef_sets()
    co = Company(company_name="Test Co", branch_name="Kuwait Branch", reporting_date="2025-09-30",
                 reporting_period="Q3 2025")
    res = run_all(inp, st, cs, co)
    png = save_report_chart(res, str(tmp_path / "c.png"))
    for model in (build_full_report(co, inp, st, res, cs, png),
                  build_coef_report(co, inp, st, res, cs)):
        export_word(str(tmp_path / "r.docx"), model)
        export_pdf(str(tmp_path / "r.pdf"), model)
        assert (tmp_path / "r.docx").stat().st_size > 5000
        assert (tmp_path / "r.pdf").read_bytes().startswith(b"%PDF")
    export_coef_excel(str(tmp_path / "k.xlsx"), model)
    assert (tmp_path / "k.xlsx").stat().st_size > 3000


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException:
        import traceback
        _msg = traceback.format_exc()
        _log_error(_msg)
        _popup("Kuwait Solvency Calculator - error", _msg[-1800:])
        sys.exit(1)
