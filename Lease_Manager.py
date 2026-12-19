#!/usr/bin/env python3
"""IFRS 16 Property Lease Manager (lessee, lessor, subleases).

Run:        python lease_manager.py            (desktop window, PyQt6)
            python lease_manager.py --web      (browser version, needs Flask)
Self-test:  python lease_manager.py --selftest
Needs:      pip install PyQt6 openpyxl reportlab pillow   (add flask for --web)
Data file:  lease_data.json (next to this script)

Conventions: discount rate is an effective annual rate, accrued daily (actual/365);
depreciation and straight-lining are by day.
"""
import base64, calendar, copy, csv, hashlib, io, json, os, re, secrets, shutil, socket, sys, tempfile, threading, webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

try:
    from flask import Flask, abort, flash, redirect, render_template_string, request, send_file, session, url_for
except ImportError:  # the desktop (PyQt) window does not need Flask; only the browser version does
    class Flask:
        def __init__(self, *a, **k):
            self.config, self.jinja_env = {}, type("Env", (), {"filters": {}})()
        def _mark(self, *a, **k):
            return lambda f: f
        route = post = get = before_request = errorhandler = _mark
    abort = flash = redirect = render_template_string = request = send_file = session = url_for = None
try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.drawing.image import Image as XLImage
    from PIL import Image as PILImage
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.utils import get_column_letter as CL
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Frame, HRFlowable, Image as PDFImage, KeepTogether, LongTable, NextPageTemplate,
                                    PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle)
    from reportlab.platypus.tableofcontents import TableOfContents
except ImportError as missing:
    print(f"A required add-on is missing: {missing.name}\n"
          f'Install it with:\n  "{sys.executable}" -m pip install PyQt6 openpyxl reportlab pillow')
    if sys.stdin and sys.stdin.isatty():
        input("Press Enter to close.")
    sys.exit(1)

DATA_FILE = Path(__file__).with_name("lease_data.json")
ONE = timedelta(days=1)

# ---------------------------------------------------------------- fields
TEXT = ["id", "property", "unit", "counterparty", "asset_class", "remarks", "head_lease"]
NUM = ["rent", "esc", "free", "rate", "incentive", "idc", "restoration", "deposit",
       "fair_value", "carrying", "residual", "share"]
CHOICE = {"role": ["lessee", "lessor"], "freq": ["1", "3", "6", "12"], "timing": ["advance", "arrears"],
          "exemption": ["none", "short-term", "low-value"], "review_type": ["rent review", "index reset"],
          "classification": ["operating", "finance"]}
FIELDS = ["id", "role", "property", "unit", "counterparty", "asset_class", "start", "end", "rent", "freq",
          "timing", "esc", "free", "rate", "exemption", "incentive", "idc", "restoration", "deposit",
          "classification", "fair_value", "carrying", "residual", "head_lease", "share", "remarks",
          "review_date", "review_type"]
LABEL = {"id": "Lease ID", "role": "We are the", "property": "Property", "unit": "Unit",
         "counterparty": "Counterparty", "asset_class": "Asset class", "start": "Start date", "end": "End date",
         "rent": "Monthly rent", "freq": "Paid every (months)", "timing": "Payment timing",
         "esc": "Fixed increase % each 12 months", "free": "Rent-free months",
         "rate": "Discount rate % a year (finance lessor: 0 = solve implicit rate)", "exemption": "Exemption (lessee)",
         "incentive": "Incentives received / paid", "idc": "Initial direct costs",
         "restoration": "Restoration cost at end (lessee)", "deposit": "Security deposit held",
         "classification": "Classification (lessor)", "fair_value": "Fair value (finance lessor)",
         "carrying": "Carrying amount (finance lessor, not sublease)", "residual": "Unguaranteed residual value",
         "head_lease": "Sublease of (head lease ID)", "share": "Share of head lease sublet %",
         "remarks": "Remarks or comments", "review_date": "Next review date (optional)", "review_type": "Review type"}


def pdate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y"):
        try:
            return datetime.strptime(str(v).strip(), f).date()
        except ValueError:
            pass
    raise ValueError(f"'{v}' is not a date (use YYYY-MM-DD)")


def add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, min(d.day, calendar.monthrange(d.year + y, m + 1)[1]))


def month_index(start, d):
    n = (d.year - start.year) * 12 + d.month - start.month
    return n - 1 if add_months(start, n) > d else n


def clean(raw):
    """Turn form / spreadsheet values into a lease record; raise ValueError if invalid."""
    r = {k: str(raw.get(k) if raw.get(k) is not None else "").strip()[:1000] for k in TEXT}
    for k, opts in CHOICE.items():
        v = str(raw.get(k) if raw.get(k) not in (None, "") else (opts[0] if k != "freq" else "1")).strip().lower()
        v = v[:-2] if k == "freq" and v.endswith(".0") else v
        if v not in opts:
            raise ValueError(f"{LABEL[k]} must be one of {', '.join(opts)}")
        r[k] = v
    for k in NUM:
        try:
            r[k] = float(str(raw.get(k) or 0).replace(",", ""))
        except ValueError:
            raise ValueError(f"{LABEL[k]} must be a number")
        if not 0 <= r[k] < 1e12:
            raise ValueError(f"{LABEL[k]} cannot be negative or that large")
    r["start"], r["end"] = pdate(raw.get("start")).isoformat(), pdate(raw.get("end")).isoformat()
    if not r["id"]:
        raise ValueError("Lease ID is required")
    s, e = pdate(r["start"]), pdate(r["end"])
    if e <= s:
        raise ValueError("End date must be after the start date")
    if (e - s).days > 366 * 99 or s.year < 1950:
        raise ValueError("Check the lease dates")
    if r["rate"] >= 100 or r["share"] > 100 or r["esc"] >= 100:
        raise ValueError("Percentages must be below 100")
    if r["role"] == "lessee":
        if r["exemption"] == "short-term" and e >= add_months(s, 12):
            raise ValueError("Short-term exemption needs a term of 12 months or less")
        if r["exemption"] == "none" and r["rate"] <= 0:
            raise ValueError("Enter a discount rate")
    elif r["classification"] == "finance":
        if r["rate"] <= 0 and r["fair_value"] <= 0:
            raise ValueError("Finance lease: enter the implicit rate or the fair value")
        if not r["head_lease"] and r["carrying"] <= 0:
            raise ValueError("Finance lease: enter the carrying amount of the asset")
    nxt = raw.get("review_date")
    r["review_date"] = pdate(nxt).isoformat() if nxt not in (None, "") else ""
    if r["review_date"] and not s <= pdate(r["review_date"]) <= e:
        raise ValueError("The next review date must fall inside the lease term")
    r["changes"] = raw.get("changes", [])
    return r


def kind_of(l):
    if l["role"] == "lessee":
        return "lessee" if l["exemption"] == "none" else "exempt"
    return "finance" if l["classification"] == "finance" else "operating"


# ---------------------------------------------------------------- cash flows
def payments(l, start, end, base, anchor):
    """{due date: (period start, amount)}; base = monthly rent, anchor = month index where it began."""
    f, out, k = int(l["freq"]), {}, 0
    while (ps := add_months(start, k * f)) <= end:
        total = 0.0
        for m in range(k * f, (k + 1) * f):
            a, b = add_months(start, m), add_months(start, m + 1)
            if a > end:
                break
            if m >= l["free"]:
                part = ((min(b, end + ONE) - a).days) / (b - a).days
                total += base * (1 + l["esc"] / 100) ** (max(m - anchor, 0) // 12) * part
        due = ps if l["timing"] == "advance" else min(add_months(start, (k + 1) * f) - ONE, end)
        out[due] = (ps, total)
        k += 1
    return out


def versions(l):
    """Cash-flow expectations over time. Each change starts a new version."""
    start, end = pdate(l["start"]), pdate(l["end"])
    kind, base, anchor = kind_of(l), l["rent"], 0
    cur = {d: a for d, (_, a) in payments(l, start, end, base, 0).items()}
    out = [dict(frm=start, until=date(9999, 12, 31), pay=cur, var={}, end=end, base=base, anchor=0)]
    for c in sorted(l["changes"], key=lambda c: c["date"]):
        if c["type"] not in ("review", "term", "space", "end"):
            continue
        d, prev = pdate(c["date"]), out[-1]
        if not start < d <= prev["end"]:
            raise ValueError(f"Change date {d} must fall inside the lease term, after the start date")
        if d <= prev["frm"]:
            raise ValueError("Only one change of terms is allowed per date")
        prev["until"] = d
        if c["type"] == "end":
            out.append(dict(frm=d, until=date(9999, 12, 31), pay={}, var={}, end=d, base=base, anchor=anchor))
            break
        if d != add_months(start, month_index(start, d)) or month_index(start, d) % int(l["freq"]):
            raise ValueError(f"Change date {d} must be the first day of a payment period")
        new_end = pdate(c["end"]) if c.get("end") else prev["end"]
        if new_end < d:
            raise ValueError("New end date is before the change date")
        if c.get("rent") not in (None, ""):
            base, anchor = float(c["rent"]), month_index(start, d)
        elif c["type"] == "space" and c.get("pct"):
            base *= 1 - float(c["pct"]) / 100
        new = {due: a for due, (ps, a) in payments(l, start, new_end, base, anchor).items() if ps >= d}
        var = {}
        if kind == "operating" and c["type"] == "review":  # index uplift: income as earned
            old = {k: v for k, v in prev["pay"].items() if k >= d}
            var = {k: v - old.get(k, 0) for k, v in new.items()}
            new = {k: old.get(k, 0) for k in new}
        out.append(dict(frm=d, until=date(9999, 12, 31), pay=new, var=var, end=new_end, base=base, anchor=anchor))
    return out


def pv(flows, at, rate):
    return sum(a / (1 + rate) ** ((d - at).days / 365) for d, a in flows.items())


def solve_rate(flows, start, residual, end, target):
    lo, hi = -0.5, 2.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if pv(flows, start, mid) + residual / (1 + mid) ** ((end - start).days / 365) > target:
            lo = mid
        else:
            hi = mid
    return mid


# ---------------------------------------------------------------- engine
BAL = {"liab": ["liab_add", "liab_remeas", "liab_int", "liab_paid", "liab_derec"],
       "rou": ["rou_add", "rou_remeas", "rou_derec", "rou_dep", "rou_imp"],
       "prov": ["prov_add", "prov_remeas", "prov_int", "prov_used"],
       "ni": ["ni_add", "ni_remeas", "ni_int", "ni_rec", "ni_derec"],
       "acc": ["acc_inc", "acc_pl", "acc_cash", "acc_wo"],
       "idc": ["idc_add", "idc_amort", "idc_wo"]}
OTHER = ["gain", "var", "cash"]
MOVES = [m for v in BAL.values() for m in v] + OTHER
INPUTS = ["pct", "incentive", "idc_in", "restoration", "carrying", "residual", "fee", "var_in", "imp_in"]


def run_lease(l, derecog=None, carrying=None):
    """Roll one lease forward. derecog = {date: (share, sublease id)} for finance subleases."""
    derecog = derecog or {}
    start = pdate(l["start"])
    kind, vs = kind_of(l), versions(l)
    final = vs[-1]["end"]
    ev = {}
    for c in l["changes"]:
        ev.setdefault(pdate(c["date"]), []).append(c)
    rate = r0 = l["rate"] / 100
    if kind == "finance" and rate == 0:
        rate = r0 = solve_rate(vs[0]["pay"], start, l["residual"], vs[0]["end"], l["fair_value"] + l["idc"])
    # row dates
    days = {start, final}
    for v in vs:
        days |= {d for d in v["pay"] if v["frm"] <= d < v["until"] and d <= final}
    for d in list(ev) + list(derecog):
        days |= {d, d - ONE}
    m = start.replace(day=1)
    while m <= final:
        days.add(add_months(m, 1) - ONE)
        m = add_months(m, 1)
    days = sorted(d for d in days if start <= d <= final)
    bal = {k: 0.0 for k in BAL}
    rows, journals, prev, vi = [], [], start, 0
    prevdep = start - ONE

    def J(d, dr, cr, amt, text):
        if abs(amt) > 0.005:
            if amt < 0:
                dr, cr, amt = cr, dr, -amt
            journals.append(dict(date=d, lease=l["id"], dr=dr, cr=cr, amount=amt, text=text))

    for d in days:
        n = {k: 0.0 for k in MOVES + INPUTS}
        row = dict(lease=l["id"], kind=kind, cls=l["asset_class"] or "Other", date=d, days=(d - prev).days,
                   ddays=(d - prevdep).days, rate=rate, new_rate=None, flags=set(), head_row=None)
        o = dict(bal)
        changes = ev.get(d, [])
        while vi + 1 < len(vs) and vs[vi + 1]["frm"] <= d:
            vi += 1
        v = vs[vi]
        row.update(ver=vi, end=v["end"])
        main = next((c for c in changes if c["type"] in ("review", "term", "space", "end")), None)
        paid = v["pay"].get(d, 0.0)
        upl = v["var"].get(d, 0.0)
        row["paid"] = paid + upl
        newrate = rate
        if main and main["type"] in ("term", "space") and main.get("rate") not in (None, ""):
            newrate = float(main["rate"]) / 100
            row["new_rate"] = newrate
        rem = max((v["end"] - prevdep).days, row["ddays"], 1)
        for c in changes:
            if c["type"] == "variable":
                n["var_in"] += float(c.get("amount") or 0)
        if d == start:
            row["flags"].add("start")
            n["incentive"], n["idc_in"] = l["incentive"], l["idc"]
        if main:
            row["flags"].add(main["type"])
            n["fee"] = float(main.get("fee") or 0)

        if kind == "lessee":
            n["liab_int"] = o["liab"] * ((1 + rate) ** (row["days"] / 365) - 1)
            n["prov_int"] = o["prov"] * ((1 + r0) ** (row["days"] / 365) - 1)
            if d == start:
                n["restoration"] = l["restoration"]
                n["liab_add"] = pv({k: a for k, a in v["pay"].items() if k > start}, start, rate)
                n["prov_add"] = l["restoration"] / (1 + r0) ** ((v["end"] - start).days / 365)
                n["rou_add"] = n["liab_add"] + paid - l["incentive"] + l["idc"] + n["prov_add"]
            if d in derecog:
                n["pct"] = derecog[d][0]
                n["rou_derec"] = -o["rou"] * n["pct"]
                row["flags"].add("sublet")
                row["sub"] = derecog[d][1]
            if main:
                before = o["liab"] + n["liab_int"]
                if main["type"] == "end":
                    n["liab_derec"], n["rou_derec"] = -before, -o["rou"]
                    n["gain"] = before - o["rou"] - n["fee"]
                    n["prov_used"] = -(o["prov"] + n["prov_int"])
                else:
                    if main["type"] == "space":
                        old_end = vs[vi - 1]["end"]  # no % given: share of remaining term given up
                        n["pct"] = (float(main["pct"]) / 100 if main.get("pct") else
                                    max(1 - ((v["end"] - d).days + 1) / ((old_end - d).days + 1), 0))
                        n["liab_derec"], n["rou_derec"] = -before * n["pct"], -o["rou"] * n["pct"]
                    new = pv({k: a for k, a in v["pay"].items() if k >= d}, d, newrate)
                    n["liab_remeas"] = new - before - n["liab_derec"]
                    n["rou_remeas"] = max(n["liab_remeas"], -(o["rou"] + n["rou_derec"]))
                    n["gain"] = -n["liab_derec"] + n["rou_derec"] + n["rou_remeas"] - n["liab_remeas"]
                    if l["restoration"] and v["end"] != vs[vi - 1]["end"]:
                        n["restoration"] = l["restoration"]
                        target = l["restoration"] / (1 + r0) ** ((v["end"] - d).days / 365)
                        n["prov_remeas"] = target - (o["prov"] + n["prov_int"])
                        n["rou_remeas"] += n["prov_remeas"]
            n["liab_paid"] = -paid if d > start else 0.0
            rou = o["rou"] + n["rou_add"] + n["rou_remeas"] + n["rou_derec"]
            for c in changes:
                if c["type"] == "impairment":
                    n["imp_in"] += float(c.get("amount") or 0)
                    n["rou_imp"] = -min(n["imp_in"], rou)
            rou += n["rou_imp"]
            if not (main and main["type"] == "end"):
                n["rou_dep"] = -rou * row["ddays"] / rem
            if d == final and not (main and main["type"] == "end"):
                n["prov_used"] = -(o["prov"] + n["prov_add"] + n["prov_int"] + n["prov_remeas"])
            n["var"] = n["var_in"]
            n["cash"] = paid + n["var_in"] + n["fee"]
            J(d, "Right-of-use asset", "Lease liability", n["liab_add"], "Lease recognised")
            J(d, "Right-of-use asset", "Cash", (paid if d == start else 0) - n["incentive"] + n["idc_in"],
              "Payments, incentives and costs at start")
            J(d, "Right-of-use asset", "Restoration provision", n["prov_add"] + n["prov_remeas"], "Restoration")
            J(d, "Right-of-use asset", "Lease liability", n["liab_remeas"], "Remeasurement")
            J(d, "Right-of-use asset", "Lease liability", n["rou_remeas"] - n["liab_remeas"] - n["prov_remeas"], "Excess to P&L")
            J(d, "Lease liability", "Gain or loss on lease change", n["rou_remeas"] - n["liab_remeas"] - n["prov_remeas"], "Excess to P&L")
            J(d, "Interest expense", "Lease liability", n["liab_int"], "Interest")
            J(d, "Lease liability", "Cash", -n["liab_paid"], "Lease payment")
            J(d, "Lease liability", "Gain or loss on lease change", -n["liab_derec"], "Derecognition")
            if "sublet" not in row["flags"]:
                J(d, "Gain or loss on lease change", "Right-of-use asset", -n["rou_derec"], "Derecognition")
            J(d, "Gain or loss on lease change", "Cash", n["fee"], "Termination fee")
            J(d, "Depreciation", "Right-of-use asset", -n["rou_dep"], "Depreciation")
            J(d, "Impairment loss", "Right-of-use asset", -n["rou_imp"], "Impairment")
            J(d, "Finance cost - provision", "Restoration provision", n["prov_int"], "Unwinding")
            J(d, "Restoration provision", "Cash", -n["prov_used"], "Provision settled")
            J(d, "Variable lease expense", "Cash", n["var_in"], "Variable rent")

        elif kind in ("exempt", "operating"):
            lessor = kind == "operating"
            end_now = main and main["type"] == "end"
            future = sum(a for k, a in v["pay"].items() if k >= d)
            if d == start:
                n["acc_inc"] = l["incentive"] if lessor else -l["incentive"]
                if lessor:
                    n["idc_add"] = l["idc"]
            if end_now:
                n["acc_wo"], n["idc_wo"] = -o["acc"], -o["idc"]
                n["gain"] = n["acc_wo"] + n["idc_wo"] + (n["fee"] if lessor else -n["fee"])
            elif lessor:
                n["acc_pl"] = (future - o["acc"] - n["acc_inc"]) * row["ddays"] / rem
                n["acc_cash"] = -paid
                n["idc_amort"] = -(o["idc"] + n["idc_add"]) * row["ddays"] / rem
                n["var"] = upl + n["var_in"]
            else:
                n["acc_pl"] = -(future + o["acc"] + n["acc_inc"]) * row["ddays"] / rem
                n["acc_cash"] = paid
                n["var"] = n["var_in"]
            n["cash"] = paid + upl + n["var_in"] + n["fee"]
            if lessor:
                J(d, "Accrued rent", "Cash", n["acc_inc"], "Incentive paid")
                J(d, "Deferred initial direct costs", "Cash", n["idc_add"], "Direct costs")
                J(d, "Accrued rent", "Rental income", n["acc_pl"], "Straight-line income")
                J(d, "Cash", "Accrued rent", -n["acc_cash"], "Rent received")
                J(d, "Cash", "Variable rental income", n["var"], "Variable rent")
                J(d, "Amortisation of direct costs", "Deferred initial direct costs", -n["idc_amort"], "Amortisation")
                J(d, "Gain or loss on lease change", "Accrued rent", -n["acc_wo"], "Write-off")
                J(d, "Gain or loss on lease change", "Deferred initial direct costs", -n["idc_wo"], "Write-off")
                J(d, "Cash", "Gain or loss on lease change", n["fee"], "Termination fee")
            else:
                J(d, "Cash", "Prepaid or accrued rent", -n["acc_inc"], "Incentive received")
                J(d, "Lease expense", "Prepaid or accrued rent", -n["acc_pl"], "Straight-line expense")
                J(d, "Prepaid or accrued rent", "Cash", n["acc_cash"], "Rent paid")
                J(d, "Variable lease expense", "Cash", n["var"], "Variable rent")
                J(d, "Prepaid or accrued rent", "Gain or loss on lease change", n["acc_wo"], "Write-back")
                J(d, "Gain or loss on lease change", "Cash", n["fee"], "Termination fee")

        else:  # finance lessor
            res_pv = lambda at, r: l["residual"] / (1 + r) ** ((v["end"] - at).days / 365)
            n["ni_int"] = o["ni"] * ((1 + rate) ** (row["days"] / 365) - 1)
            if d == start:
                n["residual"] = l["residual"]
                n["carrying"] = carrying if carrying is not None else l["carrying"]
                n["ni_add"] = pv({k: a for k, a in v["pay"].items() if k > start}, start, rate) + res_pv(start, rate)
                n["gain"] = n["ni_add"] + paid - n["carrying"] - l["idc"]
            if main and main["type"] == "review":
                n["residual"] = l["residual"]
                new = pv({k: a for k, a in v["pay"].items() if k >= d}, d, rate) + res_pv(d, rate)
                n["ni_remeas"] = new - o["ni"] - n["ni_int"]
                n["gain"] = n["ni_remeas"]
            elif main and main["type"] != "end":
                raise ValueError("A finance lease granted supports only rent review and termination")
            if main and main["type"] == "end":
                n["ni_derec"] = -(o["ni"] + n["ni_int"])
                n["gain"] = n["fee"]
            n["ni_rec"] = -paid if d > start else 0.0
            if d == final and not (main and main["type"] == "end"):
                n["ni_derec"] = -(o["ni"] + n["ni_add"] + n["ni_int"] + n["ni_remeas"] + n["ni_rec"])
            n["var"] = n["var_in"]
            n["cash"] = paid + n["var_in"] + n["fee"]
            asset = "Right-of-use asset" if l["head_lease"] else "Property asset"
            if d == start:
                J(d, "Net investment in lease", asset, n["carrying"], "Underlying asset derecognised")
                J(d, "Net investment in lease", "Cash", l["idc"], "Direct costs")
                J(d, "Net investment in lease", "Gain or loss on finance lease", n["gain"], "Day-one result")
                J(d, "Cash", "Net investment in lease", paid, "Received at start")
            J(d, "Net investment in lease", "Finance income", n["ni_int"], "Finance income")
            J(d, "Cash", "Net investment in lease", -n["ni_rec"], "Rent received")
            J(d, "Net investment in lease", "Gain or loss on finance lease", n["ni_remeas"], "Remeasurement")
            J(d, asset, "Net investment in lease", -n["ni_derec"], "Asset returned")
            J(d, "Cash", "Gain or loss on finance lease", n["fee"], "Termination fee")
            J(d, "Cash", "Variable rental income", n["var"], "Variable rent")

        for b, cols in BAL.items():
            bal[b] = o[b] + sum(n[c] for c in cols)
            row[b + "_open"], row[b] = o[b], bal[b]
        row.update(n)
        rows.append(row)
        rate, prev, prevdep = newrate, d, d
    return dict(lease=l, kind=kind, rows=rows, versions=vs, journals=journals, rate=r0, final=final)


def run_all(leases):
    ids = {l["id"]: l for l in leases}
    subs = {}
    for l in leases:
        h = l["head_lease"]
        if h:
            head = ids.get(h)
            if l["role"] != "lessor" or not head or head["role"] != "lessee":
                raise ValueError(f"{l['id']}: a sublease must be a lessor lease pointing to a lessee head lease")
            if l["classification"] == "finance":
                if head["exemption"] != "none":
                    raise ValueError(f"{l['id']}: head lease is exempt, so the sublease must be operating")
                s = pdate(l["start"])
                if not pdate(head["start"]) < s <= versions(head)[-1]["end"] or l["share"] <= 0:
                    raise ValueError(f"{l['id']}: sublease must start inside the head lease term and have a share %")
                if s in subs.get(h, {}):
                    raise ValueError("Two finance subleases cannot start on the same day")
                subs.setdefault(h, {})[s] = (l["share"] / 100, l["id"])
    res = {l["id"]: run_lease(l, subs.get(l["id"])) for l in leases if l["role"] == "lessee"}
    for l in leases:
        if l["role"] == "lessor":
            carrying = None
            if l["head_lease"] and l["classification"] == "finance":
                carrying = -next(r["rou_derec"] for r in res[l["head_lease"]]["rows"] if r.get("sub") == l["id"])
            res[l["id"]] = run_lease(l, carrying=carrying)
    return [res[l["id"]] for l in leases]


# ---------------------------------------------------------------- reporting
MOVEMENTS = [
    ("Lease liabilities", "lessee", "liab", ["New leases", "Remeasurements", "Interest", "Payments", "Derecognised"]),
    ("Right-of-use assets", "lessee", "rou", ["New leases", "Remeasurements", "Derecognised", "Depreciation", "Impairment"]),
    ("Restoration provisions", "lessee", "prov", ["New", "Remeasurements", "Unwinding", "Used or released"]),
    ("Net investment in finance leases", "finance", "ni", ["New leases", "Remeasurements", "Finance income", "Receipts", "Derecognised"]),
    ("Accrued rent (operating leases granted)", "operating", "acc", ["Incentives paid", "Income recognised", "Billed", "Written off"]),
    ("Deferred direct costs (operating leases granted)", "operating", "idc", ["Additions", "Amortisation", "Written off"]),
    ("Prepaid or (accrued) rent on exempt leases", "exempt", "acc", ["Incentives", "Expense", "Paid", "Written back"]),
]
# (section, label, kind, column, sign)
PL = [
    ("Lessee", "Depreciation of right-of-use assets", "lessee", "rou_dep", -1),
    ("Lessee", "Interest on lease liabilities", "lessee", "liab_int", 1),
    ("Lessee", "Short-term and low-value lease expense", "exempt", "acc_pl", -1),
    ("Lessee", "Variable lease payments expensed", "lessee,exempt", "var", 1),
    ("Lessee", "Impairment of right-of-use assets", "lessee", "rou_imp", -1),
    ("Lessee", "Gain or (loss) on lease changes", "lessee,exempt", "gain", 1),
    ("Lessee", "Additions to right-of-use assets", "lessee", "rou_add", 1),
    ("Lessee", "Total cash outflow for leases", "lessee,exempt", "cash", 1),
    ("Lessor - operating", "Lease income (straight-line)", "operating", "acc_pl", 1),
    ("Lessor - operating", "Variable lease income", "operating", "var", 1),
    ("Lessor - operating", "Gain or (loss) on lease changes", "operating", "gain", 1),
    ("Lessor - finance", "Selling profit and other gains or (losses)", "finance", "gain", 1),
    ("Lessor - finance", "Finance income on net investment", "finance", "ni_int", 1),
    ("Lessor - finance", "Variable lease income", "finance", "var", 1),
]
BUCKETS = ["Within 1 year", "1 to 2 years", "2 to 3 years", "3 to 4 years", "4 to 5 years", "Over 5 years"]
MATURITY = [("lessee", "Lease payments payable"), ("operating", "Operating lease payments receivable"),
            ("finance", "Finance lease payments receivable")]


def prior_period(ps, pe):
    months = (pe.year - ps.year) * 12 + pe.month - ps.month + 1
    return add_months(ps, -months), ps - ONE


def total(results, kinds, col, a, b, cls=None):
    return sum(r[col] for x in results if x["kind"] in kinds.split(",") for r in x["rows"]
               if a <= r["date"] <= b and (cls is None or r["cls"] == cls))


def balance_at(x, col, at):
    v = 0.0
    for r in x["rows"]:
        if r["date"] > at:
            break
        v = r[col]
    return v


def sublease_income(results, a, b):
    return sum(r["acc_pl"] + r["var"] if x["kind"] == "operating" else r["ni_int"]
               for x in results if x["lease"]["head_lease"] for r in x["rows"] if a <= r["date"] <= b)


def movement(results, kind, bal, a, b):
    lines = []
    for x in results:
        if x["kind"] != kind:
            continue
        o = balance_at(x, bal, a - ONE)
        m = [sum(r[c] for r in x["rows"] if a <= r["date"] <= b) for c in BAL[bal]]
        if abs(o) > 0.005 or any(abs(v) > 0.005 for v in m):
            lines.append([x["lease"]["id"], o, *m, o + sum(m)])
    return lines


def maturity(results, kind, at):
    out = [0.0] * 6
    for x in results:
        if x["kind"] != kind:
            continue
        for v in x["versions"]:
            if v["frm"] <= at < v["until"]:
                for d, amt in v["pay"].items():
                    if d > at:
                        i = next((i for i in range(5) if d <= add_months(at, 12 * (i + 1))), 5)
                        out[i] += amt + v["var"].get(d, 0)
    return out


def non_current(results, at):
    cut, s = add_months(at, 12), 0.0
    for x in results:
        if x["kind"] != "lessee":
            continue
        for v in x["versions"]:
            if v["frm"] <= at < v["until"]:
                rate = next(r["rate"] if r["new_rate"] is None else r["new_rate"]
                            for r in reversed(x["rows"]) if r["date"] <= at)
                s += pv({d: a for d, a in v["pay"].items() if d > cut}, at, rate)
    return s


def rate_at(x, at):
    return next((r["rate"] if r["new_rate"] is None else r["new_rate"]
                 for r in reversed(x["rows"]) if r["date"] <= at), 0.0)


def balances_at(results, at):
    """Year-end balances and the reconciliation of undiscounted amounts to the balance sheet."""
    bal = lambda b, k: sum(balance_at(x, b, at) for x in results if x["kind"] == k)
    h = {"liab": bal("liab", "lessee"), "rou": bal("rou", "lessee"), "ni": bal("ni", "finance"),
         "prov": bal("prov", "lessee"),
         "deposits": sum(x["lease"]["deposit"] for x in results
                         if x["lease"]["role"] == "lessor" and pdate(x["lease"]["start"]) <= at < x["final"])}
    h["noncurrent"] = non_current(results, at)
    h["current"] = h["liab"] - h["noncurrent"]
    weighted = [(balance_at(x, "liab", at), x) for x in results if x["kind"] == "lessee"]
    w = sum(b for b, _ in weighted)
    h["wa_rate"] = sum(b * rate_at(x, at) for b, x in weighted if abs(b) > 0.005) / w if w > 0.005 else 0
    h["owed"] = sum(maturity(results, "lessee", at))
    h["charges"] = h["owed"] - h["liab"]
    h["receivable"] = sum(maturity(results, "finance", at))
    h["residual"] = 0.0
    for x in results:
        if x["kind"] == "finance" and balance_at(x, "ni", at) > 0.005:
            end = next(v["end"] for v in x["versions"] if v["frm"] <= at < v["until"])
            h["residual"] += x["lease"]["residual"] / (1 + rate_at(x, at)) ** ((end - at).days / 365)
    h["unearned"] = h["receivable"] + h["residual"] - h["ni"]
    return h


def report(results, ps, pe):
    pps, ppe = prior_period(ps, pe)
    lines = [(s, l, total(results, k, c, ps, pe) * g, total(results, k, c, pps, ppe) * g) for s, l, k, c, g in PL]
    lines.insert(8, ("Lessee", "Income from subleasing", sublease_income(results, ps, pe), sublease_income(results, pps, ppe)))
    classes = sorted({r["cls"] for x in results if x["kind"] == "lessee" for r in x["rows"]})
    carried = lambda c, at: sum(balance_at(x, "rou", at) for x in results
                                if x["kind"] == "lessee" and x["rows"][0]["cls"] == c)
    by_class = [(c, carried(c, pe), -total(results, "lessee", "rou_dep", ps, pe, c),
                 carried(c, ppe), -total(results, "lessee", "rou_dep", pps, ppe, c)) for c in classes]
    heads, prior = balances_at(results, pe), balances_at(results, ppe)
    heads["income"] = total(results, "operating", "acc_pl", ps, pe) + total(results, "operating", "var", ps, pe)
    moves = lambda a, b: [(t, k, bal, h, movement(results, k, bal, a, b)) for t, k, bal, h in MOVEMENTS]
    due = lambda at: {k: maturity(results, k, at) for k, _ in MATURITY}
    return dict(lines=lines, by_class=by_class, heads=heads, prior=prior, ps=ps, pe=pe, pps=pps, ppe=ppe,
                movements=moves(ps, pe), movements_prior=moves(pps, ppe), maturity=due(pe), maturity_prior=due(ppe))


BALANCE_ROWS = [("liab", "Lease liabilities"), ("current", "of which current"), ("noncurrent", "of which non-current"),
                ("rou", "Right-of-use assets"), ("ni", "Net investment in finance leases"),
                ("prov", "Restoration provisions"), ("deposits", "Security deposits held")]
LESSEE_RECON = [("Undiscounted lease payments", "owed", 1), ("Less future finance charges", "charges", -1),
                ("Lease liabilities", "liab", 1)]
FINANCE_RECON = [("Undiscounted lease receipts", "receivable", 1), ("Less unearned finance income", "unearned", -1),
                 ("Plus discounted unguaranteed residual value", "residual", 1), ("Net investment in finance leases", "ni", 1)]


def status(x, at):
    l = x["lease"]
    if at < pdate(l["start"]):
        return "Not started"
    if any(c["type"] == "end" and pdate(c["date"]) <= at for c in l["changes"]):
        return "Terminated"
    return "Expired" if at > x["final"] else "Active"


# ---------------------------------------------------------------- Excel (live formulas)
HEAD = PatternFill("solid", fgColor="152C4C")
INPUT = PatternFill("solid", fgColor="FFF2CC")
NUMF = '#,##0;(#,##0);"-"'


def put(ws, r, c, v, fmt=None, fill=None, bold=False):
    cell = ws.cell(r, c, v)
    if isinstance(v, str) and not (v.startswith("=") and fmt in (NUMF, "0.00%", "formula", "dd-mmm-yyyy")):
        cell.data_type = "s"  # user text is never run as a formula
    if fmt and fmt != "formula":
        cell.number_format = fmt
    if fill:
        cell.fill = fill
    if bold:
        cell.font = Font(bold=True)
    return cell


def header(ws, r, names, width=16):
    for i, n in enumerate(names, 1):
        c = put(ws, r, i, n, fill=HEAD)
        c.font = Font(bold=True, color="FFFFFF")
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[CL(i)].width = width


def read_logo(raw):
    """Check an uploaded picture and return it as a small PNG in base64."""
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("The logo must be 2 MB or smaller")
    try:
        img = PILImage.open(io.BytesIO(raw), formats=("PNG", "JPEG"))
        if img.width * img.height > 25_000_000:
            raise ValueError
        img = img.convert("RGBA")
    except Exception:
        raise ValueError("The logo must be a PNG or JPG picture")
    img.thumbnail((600, 240))
    out = io.BytesIO()
    img.save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


def logo_box(logo, max_w, max_h):
    """Picture bytes and a size that fits the box without stretching."""
    raw = base64.b64decode(logo)
    w, h = PILImage.open(io.BytesIO(raw)).size
    k = min(max_w / w, max_h / h, 1)
    return io.BytesIO(raw), w * k, h * k


def export_excel(results, st, logo=None):
    ps, pe = pdate(st["period_start"]), pdate(st["period_end"])
    rep = report(results, ps, pe)
    wb = Workbook()
    ws = wb.active
    ws.title = "Settings"
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 26, 40
    pps, ppe = rep["pps"], rep["ppe"]
    for i, (k, v, f) in enumerate([("Entity", st["entity"], None), ("Currency", st["currency"], None),
                                   ("Period start", ps, "dd-mmm-yyyy"), ("Period end", pe, "dd-mmm-yyyy"),
                                   ("Prior period start", pps, "dd-mmm-yyyy"), ("Prior period end", ppe, "dd-mmm-yyyy")], 1):
        put(ws, i, 1, k, bold=True)
        put(ws, i, 2, v, f, INPUT if i > 2 else None)
    if logo:
        stream, w, h = logo_box(logo, 220, 90)
        picture = XLImage(stream)
        picture.width, picture.height = w, h
        ws.add_image(picture, "D1")
    for i, t in enumerate(["Yellow cells are inputs. Change a cash flow, rate or period date and the figures recalculate.",
                           "Journals and Register are values as at export; they do not recalculate.",
                           "Adding a lease or changing its dates is done in the app, then exported again."], 8):
        put(ws, i, 1, t)
    P0, P1, Q0, Q1 = "Settings!$B$3", "Settings!$B$4", "Settings!$B$5", "Settings!$B$6"

    # Cash flows
    cf = wb.create_sheet("Cash flows")
    header(cf, 1, ["Lease", "Group", "Version", "In force from", "In force until", "Due date",
                   "Rent", "Index uplift", "Total", "Rate"])
    cfrow, cfspan, r = {}, {}, 2
    for x in results:
        lid = x["lease"]["id"]
        for vi, v in enumerate(x["versions"]):
            first = r
            for d in sorted(v["pay"]):
                for c, (val, f, fill) in enumerate([(lid, None, None), (x["kind"], None, None), (vi, None, None),
                                                    (v["frm"], "dd-mmm-yyyy", None), (v["until"], "dd-mmm-yyyy", None),
                                                    (d, "dd-mmm-yyyy", None), (v["pay"][d], NUMF, INPUT),
                                                    (v["var"].get(d, 0), NUMF, INPUT), (f"=G{r}+H{r}", NUMF, None)], 1):
                    put(cf, r, c, val, f, fill)
                cfrow[(lid, vi, d)] = r
                r += 1
            cfspan[(lid, vi)] = (first, r - 1)

    # Schedules
    sh = wb.create_sheet("Schedules")
    fixed = ["Lease", "Group", "Class", "Date", "Days", "Dep days", "Lease end", "Rate", "New rate", "Paid", "Index uplift"]
    in_names = ["Share %", "Incentive", "Direct costs", "Restoration", "Carrying amount", "Residual",
                "Termination fee", "Variable rent", "Impairment"]
    names = fixed + in_names
    col = {k: CL(i) for i, k in enumerate(INPUTS, len(fixed) + 1)}
    for b, cols in BAL.items():
        for k in [b + "_open", *cols, b]:
            names.append(k)
            col[k] = CL(len(names))
    for k in OTHER:
        names.append(k)
        col[k] = CL(len(names))
    header(sh, 1, names, 14)
    rows_of, r = {}, 2
    for x in results:  # assign row numbers first, so subleases can point at head leases
        rows_of[x["lease"]["id"]] = r
        r += len(x["rows"])
    sublet_cell = {row["sub"]: f"{col['rou_derec']}{rows_of[x['lease']['id']] + i}"
                   for x in results for i, row in enumerate(x["rows"]) if row.get("sub")}
    disc_rate = {}
    for x in results:
        l, kind, lid = x["lease"], x["kind"], x["lease"]["id"]
        lessor, first = l["role"] == "lessor", rows_of[lid]
        for i, row in enumerate(x["rows"]):
            r, d, flags = first + i, row["date"], row["flags"]
            C = lambda k: f"{col[k]}{r}"
            for c, (v, f) in enumerate([(lid, None), (kind, None), (row["cls"], None), (d, "dd-mmm-yyyy")], 1):
                put(sh, r, c, v, f)
            put(sh, r, 5, 0 if i == 0 else f"=D{r}-D{r-1}", "formula")
            put(sh, r, 6, 1 if i == 0 else f"=D{r}-D{r-1}", "formula")
            put(sh, r, 7, row["end"], "dd-mmm-yyyy")
            if i == 0:
                put(sh, r, 8, row["rate"], "0.00%", INPUT)
            else:
                put(sh, r, 8, f"=IF(ISNUMBER(I{r-1}),I{r-1},H{r-1})", "0.00%")
            if row["new_rate"] is not None:
                put(sh, r, 9, row["new_rate"], "0.00%", INPUT)
            key = (lid, row["ver"], d)
            put(sh, r, 10, f"='Cash flows'!G{cfrow[key]}" if key in cfrow else 0, NUMF)
            put(sh, r, 11, f"='Cash flows'!H{cfrow[key]}" if key in cfrow else 0, NUMF)
            for k in INPUTS:
                if row[k]:
                    if k == "carrying" and lid in sublet_cell:
                        put(sh, r, 0 + INPUTS.index(k) + 12, f"=-{sublet_cell[lid]}", NUMF)
                    else:
                        put(sh, r, INPUTS.index(k) + 12, row[k], "0.00%" if k == "pct" else NUMF, INPUT)
            # cash-flow ranges for this version
            a, z = cfspan[(lid, row["ver"])]
            if z >= a:
                amt, due = f"'Cash flows'!$G${a}:$G${z}", f"'Cash flows'!$F${a}:$F${z}"
                pvf = lambda rate, op: f"SUMPRODUCT({amt}*({due}{op}D{r})/(1+{rate})^(({due}-D{r})/365))"
                fut = f"SUMIFS({amt},{due},\">=\"&D{r})"
            else:
                pvf, fut = (lambda rate, op: "0"), "0"
            newr = f"I{r}" if row["new_rate"] is not None else f"H{r}"
            rem = f"MAX(G{r}-(D{r}-F{r}),F{r},1)"
            F = {}
            for b, cols in BAL.items():
                F[b + "_open"] = "0" if i == 0 else f"{col[b]}{r-1}"
                F[b] = "+".join(C(k) for k in [b + "_open", *cols])
            end_now, start = "end" in flags, "start" in flags
            if kind == "lessee":
                F["liab_int"] = f"{C('liab_open')}*((1+H{r})^(E{r}/365)-1)"
                F["prov_int"] = f"{C('prov_open')}*((1+$H${first})^(E{r}/365)-1)"
                before = f"({C('liab_open')}+{C('liab_int')})"
                if start:
                    F["liab_add"] = pvf(f"H{r}", ">")
                    F["prov_add"] = f"{C('restoration')}/(1+$H${first})^((G{r}-D{r})/365)"
                    F["rou_add"] = f"{C('liab_add')}+J{r}-{C('incentive')}+{C('idc_in')}+{C('prov_add')}"
                if "sublet" in flags:
                    F["rou_derec"] = f"-{C('rou_open')}*{C('pct')}"
                if end_now:
                    F["liab_derec"], F["rou_derec"] = f"-{before}", f"-{C('rou_open')}"
                    F["gain"] = f"{before}-{C('rou_open')}-{C('fee')}"
                    F["prov_used"] = f"-({C('prov_open')}+{C('prov_int')})"
                elif flags & {"review", "term", "space"}:
                    if "space" in flags:
                        F["liab_derec"] = f"-{before}*{C('pct')}"
                        F["rou_derec"] = f"-{C('rou_open')}*{C('pct')}"
                    F["liab_remeas"] = f"{pvf(newr, '>=')}-{before}-{C('liab_derec')}"
                    extra = ""
                    if row["restoration"] and not start:
                        F["prov_remeas"] = (f"{C('restoration')}/(1+$H${first})^((G{r}-D{r})/365)"
                                            f"-({C('prov_open')}+{C('prov_int')})")
                        extra = f"+{C('prov_remeas')}"
                    floor = f"MAX({C('liab_remeas')},-({C('rou_open')}+{C('rou_derec')}))"
                    F["rou_remeas"] = floor + extra
                    F["gain"] = f"-{C('liab_derec')}+{C('rou_derec')}+{floor}-{C('liab_remeas')}"
                F["liab_paid"] = "0" if start else f"-J{r}"
                rou = f"({C('rou_open')}+{C('rou_add')}+{C('rou_remeas')}+{C('rou_derec')})"
                if row["imp_in"]:
                    F["rou_imp"] = f"-MIN({C('imp_in')},{rou})"
                if not end_now:
                    F["rou_dep"] = f"-({rou[1:-1]}+{C('rou_imp')})*F{r}/{rem}"
                if d == x["final"] and not end_now:
                    F["prov_used"] = f"-({C('prov_open')}+{C('prov_add')}+{C('prov_int')}+{C('prov_remeas')})"
                F["var"] = C("var_in")
                F["cash"] = f"J{r}+{C('var_in')}+{C('fee')}"
            elif kind in ("exempt", "operating"):
                if start:
                    F["acc_inc"] = C("incentive") if lessor else f"-{C('incentive')}"
                    if lessor:
                        F["idc_add"] = C("idc_in")
                if end_now:
                    F["acc_wo"], F["idc_wo"] = f"-{C('acc_open')}", f"-{C('idc_open')}"
                    F["gain"] = f"{C('acc_wo')}+{C('idc_wo')}{'+' if lessor else '-'}{C('fee')}"
                elif lessor:
                    F["acc_pl"] = f"({fut}-{C('acc_open')}-{C('acc_inc')})*F{r}/{rem}"
                    F["acc_cash"] = f"-J{r}"
                    F["idc_amort"] = f"-({C('idc_open')}+{C('idc_add')})*F{r}/{rem}"
                    F["var"] = f"K{r}+{C('var_in')}"
                else:
                    F["acc_pl"] = f"-({fut}+{C('acc_open')}+{C('acc_inc')})*F{r}/{rem}"
                    F["acc_cash"] = f"J{r}"
                    F["var"] = C("var_in")
                F["cash"] = f"J{r}+K{r}+{C('var_in')}+{C('fee')}"
            else:
                res = lambda rate: f"$%s$%d/(1+{rate})^((G{r}-D{r})/365)" % (col["residual"], first)
                F["ni_int"] = f"{C('ni_open')}*((1+H{r})^(E{r}/365)-1)"
                if start:
                    F["ni_add"] = f"{pvf(f'H{r}', '>')}+{res(f'H{r}')}"
                    F["gain"] = f"{C('ni_add')}+J{r}-{C('carrying')}-{C('idc_in')}"
                if "review" in flags:
                    F["ni_remeas"] = f"{pvf(f'H{r}', '>=')}+{res(f'H{r}')}-{C('ni_open')}-{C('ni_int')}"
                    F["gain"] = C("ni_remeas")
                if end_now:
                    F["ni_derec"], F["gain"] = f"-({C('ni_open')}+{C('ni_int')})", C("fee")
                F["ni_rec"] = "0" if start else f"-J{r}"
                if d == x["final"] and not end_now:
                    F["ni_derec"] = "-(" + "+".join(C(k) for k in ["ni_open", "ni_add", "ni_int", "ni_remeas", "ni_rec"]) + ")"
                F["var"] = C("var_in")
                F["cash"] = f"J{r}+{C('var_in')}+{C('fee')}"
            for k in MOVES + [b + s for b in BAL for s in ("_open", "")]:
                put(sh, r, sh[f"{col[k]}1"].column, "=" + F.get(k, "0"), NUMF)
        disc_rate[lid] = f"Schedules!H{first}"
    last = max(r for r in (sh.max_row, 2))
    for k in range(2, cf.max_row + 1):  # rate used for the current/non-current split
        lid, vi = cf.cell(k, 1).value, cf.cell(k, 3).value
        x = next(x for x in results if x["lease"]["id"] == lid)
        i = next((i for i, row in enumerate(x["rows"]) if row["ver"] == vi), 0)
        rr = rows_of[lid] + i
        put(cf, k, 10, f"=IF(ISNUMBER(Schedules!I{rr}),Schedules!I{rr},Schedules!H{rr})", "0.00%")
    sh.freeze_panes = "E2"
    sh.auto_filter.ref = f"A1:{CL(len(names))}{last}"

    rng = lambda k: f"Schedules!${col.get(k, k)}$2:${col.get(k, k)}${last}"
    lease_r, kind_r, class_r, date_r = (f"Schedules!${c}$2:${c}${last}" for c in "ABCD")

    # Movements
    mv = wb.create_sheet("Movements")
    mv.column_dimensions["A"].width = 18
    for i in range(2, 9):
        mv.column_dimensions[CL(i)].width = 18
    r = 1
    mv.sheet_properties.outlinePr.summaryBelow = True
    for title, kind, bal, heads, _ in rep["movements"]:
        ids = [x["lease"]["id"] for x in results if x["kind"] == kind]  # all, so a new period in Excel still works
        for period, a, b in (("current period", P0, P1), ("prior period", Q0, Q1)):
            put(mv, r, 1, f"{title} - {period}", bold=True)
            header(mv, r + 1, ["Lease", "Opening", *heads, "Closing"], 18)
            r += 2
            first = r
            for lid in ids:
                put(mv, r, 1, lid)
                crit = f'{lease_r},$A{r}'
                put(mv, r, 2, "=" + "+".join(f'SUMIFS({rng(c)},{crit},{date_r},"<"&{a})' for c in BAL[bal]), NUMF)
                for j, c in enumerate(BAL[bal], 3):
                    put(mv, r, j, f'=SUMIFS({rng(c)},{crit},{date_r},">="&{a},{date_r},"<="&{b})', NUMF)
                n = len(BAL[bal]) + 3
                put(mv, r, n, f"=SUM(B{r}:{CL(n-1)}{r})", NUMF)
                mv.row_dimensions[r].outlineLevel = 1
                r += 1
            put(mv, r, 1, "Total", bold=True)
            for j in range(2, len(BAL[bal]) + 4):
                put(mv, r, j, f"=SUM({CL(j)}{first}:{CL(j)}{r-1})" if ids else 0, NUMF, bold=True)
            r += 2

    # Disclosures
    dc = wb.create_sheet("Disclosures", 1)
    dc.column_dimensions["A"].width = 52
    for c in "BCDEFGHI":
        dc.column_dimensions[c].width = 18
    put(dc, 1, 1, "IFRS 16 disclosures", bold=True)
    header(dc, 2, ["Amounts recognised", "Current period", "Prior period"], 18)
    dc.column_dimensions["A"].width = 52
    r = 3

    def sumk(kinds, c, a, b, g):
        s = "+".join(f'SUMIFS({rng(c)},{kind_r},"{k}",{date_r},">="&{a},{date_r},"<="&{b})' for k in kinds.split(","))
        return f"={'-' if g < 0 else ''}({s})"

    spec = list(PL)
    spec.insert(8, ("Lessee", "Income from subleasing", None, None, 1))
    section = None
    subs = [x for x in results if x["lease"]["head_lease"]]
    for s, label, kinds, c, g in spec:
        if s != section:
            put(dc, r, 1, s, bold=True)
            section, r = s, r + 1
        put(dc, r, 1, label)
        for j, (a, b) in enumerate([(P0, P1), (Q0, Q1)], 2):
            if kinds:
                put(dc, r, j, sumk(kinds, c, a, b, g), NUMF)
            else:
                parts = [f'SUMIFS({rng(k)},{lease_r},Register!A{results.index(x)+2},{date_r},">="&{a},{date_r},"<="&{b})'
                         for x in subs for k in (["acc_pl", "var"] if x["kind"] == "operating" else ["ni_int"])]
                put(dc, r, j, "=" + "+".join(parts) if parts else 0, NUMF)
        r += 1
    r += 1
    put(dc, r, 1, "Balances at period end", bold=True)
    header(dc, r + 1, ["", "Current period", "Prior period"], 18)
    dc.column_dimensions["A"].width = 52
    r += 2
    ends = [(2, "B", P1, P0), (3, "C", Q1, Q0)]
    C_ = lambda c: f"'Cash flows'!${c}$2:${c}${max(cf.max_row, 2)}"
    closing = lambda b, k, at: "+".join(f'SUMIFS({rng(c)},{kind_r},"{k}",{date_r},"<="&{at})' for c in BAL[b])

    def lease_cells(x, at):
        """Balance and rate of one lease at a date, as formulas."""
        a, b = rows_of[x["lease"]["id"]], rows_of[x["lease"]["id"]] + len(x["rows"]) - 1
        of = lambda c: f"Schedules!${c}${a}:${c}${b}"
        hit = f"MATCH({at},{of('D')},1)"
        rate = f"IFERROR(IF(ISNUMBER(INDEX({of('I')},{hit})),INDEX({of('I')},{hit}),INDEX({of('H')},{hit})),0)"
        bal = lambda key: "+".join(f'SUMIFS({rng(c)},{lease_r},Register!$A${results.index(x)+2},{date_r},"<="&{at})' for c in BAL[key])
        return bal, rate

    at_row = {}
    for i, (key, label) in enumerate(BALANCE_ROWS):
        at_row[key] = r + i
    wa_row = r + len(BALANCE_ROWS)
    reg = lambda k, x: f"Register!${CL(list(FIELDS).index(k)+1)}${results.index(x)+2}"
    for j, col_, at, _ in ends:
        nc = (f'SUMPRODUCT(({C_("B")}="lessee")*({C_("D")}<={at})*({C_("E")}>{at})*({C_("F")}>EDATE({at},12))'
              f'*{C_("I")}/(1+{C_("J")})^(({C_("F")}-{at})/365))')
        deposits = [f"{reg('deposit', x)}*({reg('start', x)}<={at})*(DATE({x['final']:%Y,%m,%d})>{at})"
                    for x in results if x["lease"]["role"] == "lessor"]
        f = {"liab": closing("liab", "lessee", at), "noncurrent": nc, "current": f"{col_}{at_row['liab']}-{col_}{at_row['noncurrent']}",
             "rou": closing("rou", "lessee", at), "ni": closing("ni", "finance", at), "prov": closing("prov", "lessee", at),
             "deposits": "+".join(deposits) or "0"}
        for key, label in BALANCE_ROWS:
            put(dc, at_row[key], 1, f"Lease liabilities: {label[9:]}" if label.startswith("of which") else label)
            put(dc, at_row[key], j, "=" + f[key], NUMF)
        weighted = []
        for x in results:
            if x["kind"] == "lessee":
                bal, rate = lease_cells(x, at)
                weighted.append(f"({bal('liab')})*{rate}")
        put(dc, wa_row, 1, "Weighted average IBR on lease liabilities")
        put(dc, wa_row, j, f"=IFERROR(({'+'.join(weighted) or 0})/{col_}{at_row['liab']},0)", "0.00%")
    r = wa_row + 2
    put(dc, r, 1, "Right-of-use assets by class", bold=True)
    header(dc, r + 1, ["Class", "Carrying amount, current", "Carrying amount, prior", "Depreciation, current", "Depreciation, prior"], 18)
    dc.column_dimensions["A"].width = 52
    r += 2
    for c, *_ in rep["by_class"]:
        put(dc, r, 1, c)
        for j, _, at, frm in ends:
            put(dc, r, j, "=" + "+".join(f'SUMIFS({rng(k)},{kind_r},"lessee",{class_r},$A{r},{date_r},"<="&{at})' for k in BAL["rou"]), NUMF)
            put(dc, r, j + 2, f'=-SUMIFS({rng("rou_dep")},{kind_r},"lessee",{class_r},$A{r},{date_r},">="&{frm},{date_r},"<="&{at})', NUMF)
        r += 1
    r += 1
    put(dc, r, 1, "Maturity analysis (undiscounted)", bold=True)
    header(dc, r + 1, ["Due after each period end", *BUCKETS, "Total"], 18)
    dc.column_dimensions["A"].width = 52
    r += 2
    total_cell = {}
    for kind, label in MATURITY:
        for j, _, at, _ in ends:
            put(dc, r, 1, label if j == 2 else f"{label} (prior period)")
            for i in range(6):
                crit = f'{C_("B")},"{kind}",{C_("D")},"<="&{at},{C_("E")},">"&{at},{C_("F")},">"&EDATE({at},{12*i})'
                if i < 5:
                    crit += f',{C_("F")},"<="&EDATE({at},{12*(i+1)})'
                put(dc, r, i + 2, f"=SUMIFS({C_('I')},{crit})", NUMF)
            put(dc, r, 8, f"=SUM(B{r}:G{r})", NUMF)
            total_cell[kind, j] = f"H{r}"
            r += 1
    for title, recon, kind in (("Lessee: payments to lease liabilities", LESSEE_RECON, "lessee"),
                               ("Lessor: finance lease receipts to net investment", FINANCE_RECON, "finance")):
        r += 1
        put(dc, r, 1, title, bold=True)
        header(dc, r + 1, ["", "Current period", "Prior period"], 18)
        dc.column_dimensions["A"].width = 52
        r += 2
        for j, col_, at, _ in ends:
            if kind == "lessee":
                cells = [f"={total_cell[kind, j]}", f"={total_cell[kind, j]}-{col_}{at_row['liab']}", f"={col_}{at_row['liab']}"]
            else:
                residual = []
                for x in results:
                    if x["kind"] == "finance":
                        bal, rate = lease_cells(x, at)
                        end = f"DATE({x['versions'][0]['end']:%Y,%m,%d})"
                        value = f"Schedules!${col['residual']}${rows_of[x['lease']['id']]}"
                        residual.append(f"IF(({bal('ni')})>0.005,{value}/(1+{rate})^(({end}-{at})/365),0)")
                cells = [f"={total_cell[kind, j]}", f"={col_}{r}+{col_}{r+2}-{col_}{r+3}",
                         "=" + ("+".join(residual) or "0"), f"={col_}{at_row['ni']}"]
            for i, ((label, _, _), formula) in enumerate(zip(recon, cells)):
                put(dc, r + i, 1, label)
                put(dc, r + i, j, formula, NUMF)
        r += len(recon)

    # Register and journals (values)
    rg = wb.create_sheet("Register", 1)
    header(rg, 1, [LABEL[k] for k in FIELDS] + ["Status"], 18)
    for i, x in enumerate(results, 2):
        for j, k in enumerate(FIELDS, 1):
            v = x["lease"][k]
            put(rg, i, j, pdate(v) if k in ("start", "end") else v, "dd-mmm-yyyy" if k in ("start", "end") else None)
        put(rg, i, len(FIELDS) + 1, status(x, pe))
    jn = wb.create_sheet("Journals")
    header(jn, 1, ["Date", "Lease", "Debit", "Credit", "Amount", "Description"], 24)
    for i, j in enumerate(sorted((j for x in results for j in x["journals"] if ps <= j["date"] <= pe),
                                 key=lambda j: (j["date"], j["lease"])), 2):
        for c, (k, f) in enumerate([("date", "dd-mmm-yyyy"), ("lease", None), ("dr", None), ("cr", None),
                                    ("amount", "#,##0.00"), ("text", None)], 1):
            put(jn, i, c, j[k], f)
    for s in wb.worksheets:
        s.sheet_view.showGridLines = True
        s.page_setup.orientation = "landscape"
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return out


# ---------------------------------------------------------------- PDF
def money(v):
    return "-" if abs(v) < 0.5 else (f"({-v:,.0f})" if v < 0 else f"{v:,.0f}")


PDF_SECTIONS = [("register", "Lease register"), ("disclosures", "Disclosures and balances"), ("movements", "Movements"),
                ("maturity", "Maturity and reconciliations"), ("basis", "Basis of preparation")]


def export_pdf(results, st, logo=None, sections=None, remarks=False, signoff=None, draft=False, single=False):
    """Board-style report: cover and contents, summary, numbered sections, running header and footer.
    single=True builds the report of the one lease passed in, with its terms, schedules and journals."""
    ps, pe = pdate(st["period_start"]), pdate(st["period_end"])
    rep = report(results, ps, pe)
    wanted = {k for k, _ in PDF_SECTIONS} if sections is None else set(sections)
    NAVY, ACCENT, BAND, LINE, GREY = (colors.HexColor(c) for c in ("#152C4C", "#1D5A9E", "#F3F6FA", "#D5DCE8", "#52607A"))
    W = 770
    title = f"IFRS 16 lease {results[0]['lease']['id']}" if single else "IFRS 16 lease report"
    period_text = f"Period {ps:%d %b %Y} to {pe:%d %b %Y}"
    stamp = f"{date.today():%d %b %Y}"
    S = getSampleStyleSheet()
    base = dict(fontName="Helvetica", fontSize=8.5, leading=11, textColor=colors.HexColor("#17233B"))
    style = lambda name, **kw: ParagraphStyle(name, **{**base, **kw})
    cell, cell_r = style("cell"), style("cell_r", alignment=2)
    head_l = style("head_l", fontName="Helvetica-Bold", textColor=colors.white)
    head_r = style("head_r", fontName="Helvetica-Bold", textColor=colors.white, alignment=2)
    h1 = style("H1", fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=NAVY, spaceBefore=4, spaceAfter=2)
    h2 = style("H2", fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=ACCENT, spaceBefore=12, spaceAfter=5)
    body = style("body", fontSize=9, leading=13)
    note = style("note", fontSize=8, leading=11, textColor=GREY)
    P = lambda t, s=cell: Paragraph(escape(str(t)), s)

    class Doc(BaseDocTemplate):
        def afterFlowable(self, f):
            if isinstance(f, Paragraph) and f.style.name == "H1":
                self.notify("TOCEntry", (0, f.getPlainText(), self.page))

    class Numbered(rl_canvas.Canvas):
        """Adds the cover bar, running header, footer, page numbers and the Draft mark once the page count is known."""
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                self.decorate(self._pageNumber, total)
                super().showPage()
            super().save()

        def decorate(self, n, total):
            self.saveState()
            width, height = landscape(A4)
            if n == 1:
                self.setFillColor(NAVY)
                self.rect(0, 0, 26, height, stroke=0, fill=1)
                self.setFillColor(ACCENT)
                self.rect(26, 0, 5, height, stroke=0, fill=1)
            else:
                self.setFont("Helvetica-Bold", 9)
                self.setFillColor(NAVY)
                self.drawString(36, height - 32, st["entity"][:70])
                self.setFont("Helvetica", 8.5)
                self.setFillColor(GREY)
                self.drawRightString(width - 36, height - 32, f"{title}  |  {period_text}")
                self.setStrokeColor(ACCENT)
                self.setLineWidth(1)
                self.line(36, height - 40, width - 36, height - 40)
                self.setStrokeColor(LINE)
                self.setLineWidth(0.5)
                self.line(36, 34, width - 36, 34)
                self.setFont("Helvetica", 8)
                self.drawString(36, 22, f"{'Draft' if draft else 'Final'}  |  Amounts in {st['currency']}  |  Prepared {stamp}")
                self.drawRightString(width - 36, 22, f"Page {n} of {total}")
            if draft:
                self.setFillColor(colors.HexColor("#b00020"))
                self.setFillAlpha(0.10)
                self.setFont("Helvetica-Bold", 130)
                self.translate(width / 2, height / 2)
                self.rotate(32)
                self.drawCentredString(0, -45, "DRAFT")
            self.restoreState()

    out = io.BytesIO()
    doc = Doc(out, pagesize=landscape(A4), leftMargin=36, rightMargin=36, topMargin=54, bottomMargin=46,
              title=f"{st['entity']} - {title}", author=st["entity"], subject=period_text)
    doc.addPageTemplates([PageTemplate(id="cover", frames=[Frame(70, 40, 700, 515, id="c", leftPadding=0, rightPadding=0)]),
                          PageTemplate(id="body", frames=[Frame(36, 46, W, 595 - 54 - 46, id="b", leftPadding=0, rightPadding=0,
                                                                topPadding=0, bottomPadding=0)])])
    count, pending = [0], []

    def take():
        """A section heading travels with the first thing under it, so it is never left alone at the foot of a page."""
        out_ = list(pending)
        pending.clear()
        return out_

    def table(heading, head, rows, weights, text=(0,), total=(), band=(), width=W, sub=False):
        """One table: navy header, banded rows, bold total rows; numbers right-aligned, long tables repeat the header."""
        widths = [width * w / sum(weights) for w in weights]
        data = [[P(h, head_l if i in text else head_r) for i, h in enumerate(head)]]
        for r, row in enumerate(rows):
            data.append([P(c, cell) if i in text else P(c, style("n", alignment=2, fontName="Helvetica-Bold" if r in total else "Helvetica"))
                         for i, c in enumerate(row)] if r not in band else [P(row[0], style("b", fontName="Helvetica-Bold", textColor=NAVY))] + [""] * (len(head) - 1))
        t = LongTable(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
        ts = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
              ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
              ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BAND]), ("LINEBELOW", (0, -1), (-1, -1), 0.8, NAVY)]
        for r in total:
            ts += [("BACKGROUND", (0, r + 1), (-1, r + 1), colors.HexColor("#E3EAF4")), ("LINEABOVE", (0, r + 1), (-1, r + 1), 0.8, NAVY)]
        for r in band:
            ts += [("BACKGROUND", (0, r + 1), (-1, r + 1), colors.HexColor("#E3EAF4")), ("SPAN", (0, r + 1), (-1, r + 1))]
        t.setStyle(TableStyle(ts))
        block = take() + ([P(heading, h2), t, Spacer(1, 4)] if heading else [t, Spacer(1, 4)])
        story.extend([KeepTogether(block)] if len(rows) <= 24 else [CondPageBreak(110)] + block)

    def section(name, need=190):
        count[0] += 1
        story.extend([CondPageBreak(need), Spacer(1, 14)])
        pending.extend([Paragraph(escape(f"{count[0]}. {name}"), h1), HRFlowable(width="100%", thickness=0.6, color=LINE, spaceBefore=0, spaceAfter=4)])

    # ---------------------------------------------------------------- cover
    story = []
    if logo:
        stream, w, h = logo_box(logo, 190, 70)
        story.append(PDFImage(stream, width=w, height=h, hAlign="LEFT"))
        story.append(Spacer(1, 26))
    else:
        story.append(Spacer(1, 40))
    cover = lambda text, **kw: Paragraph(escape(text), style("cv", **kw))
    story += [cover("IFRS 16 LEASES", fontName="Helvetica-Bold", fontSize=10, textColor=ACCENT, leading=14),
              cover(("Lease " + results[0]["lease"]["id"]) if single else "Lease report", fontName="Helvetica-Bold", fontSize=34, leading=40, textColor=NAVY),
              Spacer(1, 6), cover(st["entity"], fontSize=17, leading=22, textColor=NAVY),
              cover(f"{period_text}  |  Amounts in {st['currency']}", fontSize=10.5, leading=15, textColor=GREY), Spacer(1, 22)]
    who = signoff or {"prepared": "", "reviewed": "", "date": ""}
    blank = lambda v: v or " "
    sign = Table([[P("Prepared by", note), P("Reviewed by", note), P("Date", note), P("Status", note)],
                  [P(blank(who["prepared"]), body), P(blank(who["reviewed"]), body), P(blank(who["date"]), body),
                   P("Draft" if draft else "Final", style("st", fontName="Helvetica-Bold", fontSize=9,
                                                         textColor=colors.HexColor("#b00020") if draft else colors.HexColor("#1e6b3a")))]],
                 colWidths=[190, 190, 110, 90], hAlign="LEFT", rowHeights=[14, 24])
    sign.setStyle(TableStyle([("LINEBELOW", (0, 1), (-1, 1), 0.8, NAVY), ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 12)]))
    toc = TableOfContents()
    toc.dotsMinLevel = 0
    toc.levelStyles = [style("toc", fontSize=9.5, leading=15, leftIndent=0, firstLineIndent=0)]
    story += [sign, Spacer(1, 22), Paragraph("Contents", style("tc", fontName="Helvetica-Bold", fontSize=11, textColor=NAVY, leading=16)),
              Spacer(1, 4), toc, NextPageTemplate("body"), PageBreak()]

    # ---------------------------------------------------------------- summary or lease details
    h, was = rep["heads"], rep["prior"]
    cur, prv = f"{pe:%d %b %Y}", f"{rep['ppe']:%d %b %Y}"
    line = {label: now for _, label, now, _ in rep["lines"]}
    if not single:
        section("Summary")
        tile = lambda label, value, sub: Paragraph(
            f'<font size="8" color="#52607A">{escape(label)}</font><br/><font size="17" color="#152C4C"><b>{escape(value)}</b></font><br/>'
            f'<font size="8" color="#52607A">{escape(sub)}</font>', style("tile", leading=21))
        count_of = lambda k: sum(1 for x in results if x["kind"] == k and status(x, pe) == "Active")
        tiles = [[tile("Lease liabilities", money(h["liab"]), f"Current {money(h['current'])}, non-current {money(h['noncurrent'])}"),
                  tile("Right-of-use assets", money(h["rou"]), f"{count_of('lessee')} active leases as lessee"),
                  tile("Net investment in finance leases", money(h["ni"]), f"{count_of('finance')} active finance leases granted"),
                  tile("Operating lease income", money(h["income"]), f"{count_of('operating')} active operating leases granted")],
                 [tile("Interest on lease liabilities", money(line["Interest on lease liabilities"]), f"Period to {cur}"),
                  tile("Depreciation of right-of-use assets", money(line["Depreciation of right-of-use assets"]), f"Period to {cur}"),
                  tile("Total cash outflow for leases", money(line["Total cash outflow for leases"]), f"Period to {cur}"),
                  tile("Weighted average IBR", f"{h['wa_rate']*100:.2f}%", "On lease liabilities at period end")]]
        grid = Table(tiles, colWidths=[W / 4] * 4, hAlign="LEFT")
        grid.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), BAND), ("LINEABOVE", (0, 0), (-1, 0), 2, ACCENT), ("LINEABOVE", (0, 1), (-1, 1), 2, ACCENT),
                                  ("INNERGRID", (0, 0), (-1, -1), 6, colors.white), ("BOX", (0, 0), (-1, -1), 6, colors.white),
                                  ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9), ("LEFTPADDING", (0, 0), (-1, -1), 11)]))
        story += take() + [grid, Spacer(1, 6)]
        try:
            checks, warnings = pre_checks(results, ps, pe, date.today())
        except Exception:
            checks, warnings = [], []
        if checks:
            mark = lambda ok: Paragraph(f'<font color="{"#1e6b3a" if ok else "#a01222"}"><b>{"Passed" if ok else "Failed"}</b></font>', cell_r)
            story.append(P("Reconciliation checks", h2))
            ct = LongTable([[P("Check", head_l), P("Result", head_r)]] + [[P(label), mark(ok)] for label, ok, _ in checks],
                           colWidths=[W - 140, 140], hAlign="LEFT")
            ct.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BAND]),
                                    ("LINEBELOW", (0, -1), (-1, -1), 0.8, NAVY), ("TOPPADDING", (0, 0), (-1, -1), 4),
                                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6)]))
            story.append(ct)
    else:
        x = results[0]
        l = x["lease"]
        section("Lease details")
        terms = [("Role", l["role"] + ("" if x["kind"] == "lessee" else f" ({x['kind']})")),
                 ("Property and unit", f"{l['property']} {l['unit']}"), ("Counterparty", l["counterparty"]),
                 ("Term", f"{pdate(l['start']):%d %b %Y} to {x['final']:%d %b %Y}"), ("Monthly rent at start", money(l["rent"])),
                 ("Payments", f"{CHOICE_TEXT['freq'][l['freq']]}, {CHOICE_TEXT['timing'][l['timing']].lower()}"),
                 ("Rate", f"{x['rate']*100:.2f}%" if x["rate"] else "-"), ("Status at period end", status(x, pe))]
        table(None, ["Term", "Detail"], [list(t) for t in terms], [1, 3], text=(0, 1), width=560)
        if l["changes"]:
            table("Changes", ["Effective date", "What changed"],
                  [[f"{pdate(c['date']):%d %b %Y}", describe(c)] for c in l["changes"]], [1, 5], text=(0, 1))

    # ---------------------------------------------------------------- register
    if "register" in wanted and not single:
        section("Lease register", 120)
        table(None, ["Lease", "Role", "Property and unit", "Counterparty", "Start", "End", "Monthly rent", "Rate %", "Status"],
              [[x["lease"]["id"], f"{x['lease']['role']}" + ("" if x["kind"] == "lessee" else f" ({x['kind']})"),
                f"{x['lease']['property']} {x['lease']['unit']}", x["lease"]["counterparty"],
                f"{pdate(x['lease']['start']):%d %b %Y}", f"{x['final']:%d %b %Y}", money(x["lease"]["rent"]),
                f"{x['rate']*100:.2f}" if x["rate"] else "-", status(x, pe)] for x in results],
              [0.7, 1.2, 2.1, 1.6, 0.95, 0.95, 1, 0.7, 0.8], text=(0, 1, 2, 3, 4, 5, 8))

    # ---------------------------------------------------------------- disclosures
    kinds = {x["kind"] for x in results}
    own = {"lessee": "Lessee", "exempt": "Lessee", "operating": "Lessor - operating", "finance": "Lessor - finance"}
    if "disclosures" in wanted:
        section("Disclosures", 520)
        rows, bands = [], []
        for s_, label, now, prev in rep["lines"]:
            if single and s_ != own[results[0]["kind"]]:
                continue
            if s_ not in [r[0] for r in rows if r[1] == "" and r[2] == ""]:
                bands.append(len(rows))
                rows.append([s_, "", ""])
            rows.append([label, money(now), money(prev)])
        table("Amounts recognised in the period", ["", f"Period to {cur}", f"Period to {prv}"], rows, [3.2, 1, 1], band=bands, width=620)
        brows = [[(" " * 4 if n.startswith("of which") else "") + n, money(h[k]), money(was[k])]
                 for k, n in BALANCE_ROWS if not single or abs(h[k]) >= 0.5 or abs(was[k]) >= 0.5]
        if not single or "lessee" in kinds:
            brows.append(["Weighted average IBR on lease liabilities", f"{h['wa_rate']*100:.2f}%", f"{was['wa_rate']*100:.2f}%"])
        table("Balances at period end", ["", cur, prv], brows, [3.2, 1, 1], width=620)
        if rep["by_class"]:
            crows = [[c, money(a), money(b), money(d), money(e)] for c, a, d, b, e in rep["by_class"]]
            if len(crows) > 1:
                crows.append(["Total"] + [money(sum(row[i] for row in [[0, a, b, d, e] for c, a, d, b, e in rep["by_class"]])) for i in range(1, 5)])
            table("Right-of-use assets by class", ["Class", f"Carrying amount {cur}", f"Carrying amount {prv}", f"Depreciation, period to {cur}", f"Depreciation, period to {prv}"],
                  crows, [2.2, 1.2, 1.2, 1.3, 1.3], total=(len(crows) - 1,) if len(crows) > len(rep["by_class"]) else ())

    # ---------------------------------------------------------------- movements
    if "movements" in wanted:
        first = True
        for (mtitle, kind, bal, heads, lines), (*_, before) in zip(rep["movements"], rep["movements_prior"]):
            if not lines and not before:
                continue
            if first:
                section("Movements", 300)
                first = False
            add = lambda rows: [money(sum(l[i] for l in rows)) for i in range(1, len(heads) + 3)]
            table(mtitle, ["Lease", "Opening", *heads, "Closing"],
                  [[l[0], *map(money, l[1:])] for l in lines] + [[f"Total to {cur}", *add(lines)], [f"Total to {prv}", *add(before)]],
                  [1.7] + [1] * (len(heads) + 2), total=(len(lines), len(lines) + 1))

    # ---------------------------------------------------------------- maturity
    if "maturity" in wanted:
        mrows = [[f"{label} at {at}", *map(money, due[k]), money(sum(due[k]))] for k, label in MATURITY
                 if not single or k in kinds for at, due in ((cur, rep["maturity"]), (prv, rep["maturity_prior"]))]
        if mrows:
            section("Maturity and reconciliations")
            table("Maturity analysis (undiscounted)", ["", *BUCKETS, "Total"], mrows, [3] + [1] * 7)
        for rtitle, recon, key in (("Lessee: payments to lease liabilities", LESSEE_RECON, "lessee"),
                                   ("Lessor: finance lease receipts to net investment", FINANCE_RECON, "finance")):
            if not single or key in kinds:
                table(rtitle, ["", cur, prv], [[n, money(h[k] * g), money(was[k] * g)] for n, k, g in recon],
                      [3.2, 1, 1], total=(len(recon) - 1,), width=620)

    # ---------------------------------------------------------------- one lease: schedules and journals
    if single:
        x = results[0]
        sched = schedules(x, pe.month, financial_year(pe, pe.month)[0])
        if sched:
            section("Schedules")
        for t in sched:
            table(t["title"], ["Period", "Opening", *t["heads"], "Closing"],
                  [[ln["label"], money(ln["opening"]), *map(money, ln["moves"]), money(ln["closing"])] for ln in t["lines"]],
                  [1.3] + [1] * (len(t["heads"]) + 2))
        journals = [j for j in x["journals"] if ps <= j["date"] <= pe]
        if journals:
            section("Journals for the period")
            table(None, ["Date", "Debit", "Credit", "Amount", "Description"],
                  [[f"{j['date']:%d %b %Y}", j["dr"], j["cr"], f"{j['amount']:,.2f}", j["text"]] for j in journals],
                  [0.9, 2.4, 2.4, 1, 1.8], text=(0, 1, 2, 4))

    # ---------------------------------------------------------------- remarks and basis
    if remarks:
        section("Appendix: remarks")
        notes_rows = []
        for x in results:
            l = x["lease"]
            if l["remarks"]:
                notes_rows.append([l["id"], "Lease", l["remarks"]])
            notes_rows += [[l["id"], f"{pdate(c['date']):%d %b %Y} - {CHANGE_TYPES[c['type']]}", c["remarks"]]
                           for c in l["changes"] if c.get("remarks")]
        table(None, ["Lease", "Item", "Remarks"], notes_rows or [["-", "-", "No remarks recorded."]], [0.7, 2.2, 5], text=(0, 1, 2))
    if "basis" in wanted:
        section("Basis of preparation")
        notes = ["Lease liabilities are the present value of unpaid fixed payments, discounted at an effective annual rate accrued daily.",
                 "Right-of-use assets are depreciated straight-line to the end of the lease term. Ownership-transfer cases are not covered.",
                 "Short-term and low-value leases and operating leases granted are recognised straight-line.",
                 "Index or CPI changes remeasure the lessee liability when the rent changes, at the original rate.",
                 "A reduction in space or term by agreement derecognises a proportionate share, with a gain or loss.",
                 "Reassessing an extension or termination option remeasures the balances without a derecognition step.",
                 "Not covered: expected credit losses (IFRS 9), tax, foreign currency, sale and leaseback, IAS 40 fair value."]
        if ps >= date(2027, 1, 1):
            notes.append("IFRS 18 applies to this period: check income statement categories and comparatives.")
        story += take() + [Paragraph(f"&bull;&nbsp;&nbsp;{escape(n)}", style("bul", fontSize=9, leading=14, leftIndent=14, firstLineIndent=-10)) for n in notes]

    doc.multiBuild(story, canvasmaker=Numbered)
    out.seek(0)
    return out


# ---------------------------------------------------------------- checks and journal file
def check_period(a, b):
    if b <= a or a.day != 1 or (b + ONE).day != 1 or (b - a).days > 732:
        raise ValueError("The period must run from the first to the last day of a month, up to 24 months")


def pre_checks(results, ps, pe, today):
    """Independent tests of the figures before they leave the app: (checks, warnings)."""
    ppe = prior_period(ps, pe)[1]

    def present_value(kind, col, at):
        out = []
        for x in results:
            if x["kind"] != kind:
                continue
            v = next((v for v in x["versions"] if v["frm"] <= at < v["until"]), None)
            book = balance_at(x, col, at)
            if not v or (abs(book) < 0.005 and x["final"] <= at):
                continue
            rate = rate_at(x, at)
            value = pv({d: a for d, a in v["pay"].items() if d > at}, at, rate)
            if kind == "finance" and abs(book) >= 0.005:
                value += x["lease"]["residual"] / (1 + rate) ** ((v["end"] - at).days / 365)
            if abs(value - book) > 1:
                out.append(x["lease"]["id"])
        return out

    checks = []

    def add(label, failed):
        checks.append((label, not failed, "Check: " + ", ".join(sorted(set(failed))) if failed else ""))

    add("Lease liabilities equal the present value of the remaining payments",
        present_value("lessee", "liab", pe) + present_value("lessee", "liab", ppe))
    add("Net investment equals the present value of the receipts and residual",
        present_value("finance", "ni", pe) + present_value("finance", "ni", ppe))
    wrong = []
    for bal, name, sign in (("liab", "Lease liability", -1), ("rou", "Right-of-use asset", 1),
                            ("prov", "Restoration provision", -1), ("ni", "Net investment in lease", 1)):
        for x in results:
            if bal == "rou" and x["kind"] == "finance":
                continue  # a sublease credits the head lease's asset
            booked = sum(sign * j["amount"] * ((j["dr"] == name) - (j["cr"] == name)) for j in x["journals"] if j["date"] <= pe)
            if x["kind"] == "lessee":  # less any share passed to a sublease
                booked += sum(sign * j["amount"] * ((j["dr"] == name) - (j["cr"] == name)) for y in results
                              if bal == "rou" and y["kind"] == "finance" and y["lease"]["head_lease"] == x["lease"]["id"]
                              for j in y["journals"] if j["date"] <= pe)
            if abs(booked - balance_at(x, bal, pe)) > 1:
                wrong.append(x["lease"]["id"])
    add("Journals agree to the schedules", wrong)
    add("No balance is negative", [x["lease"]["id"] for x in results for col in ("liab", "rou", "prov", "ni")
                                   for at in (pe, ppe) if balance_at(x, col, at) < -1])
    warnings = [f"{what} overdue since {due:%d %b %Y}: {lid} {name}"
                for due, lid, name, _, what, late in attention(results, today) if late]
    return checks, warnings


def csv_text(v):
    """User text must not be read as a formula when the file is opened in a spreadsheet."""
    v = str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


ACCOUNTS = ["Accrued rent", "Amortisation of direct costs", "Cash", "Deferred initial direct costs", "Depreciation",
            "Finance cost - provision", "Finance income", "Gain or loss on finance lease", "Gain or loss on lease change",
            "Impairment loss", "Interest expense", "Lease expense", "Lease liability", "Net investment in lease",
            "Prepaid or accrued rent", "Property asset", "Rental income", "Restoration provision", "Right-of-use asset",
            "Variable lease expense", "Variable rental income"]


def journals_csv(results, ps, pe, codes, by):
    journals = sorted((j for x in results for j in x["journals"] if ps <= j["date"] <= pe),
                      key=lambda j: (j["date"], j["lease"]))
    text = io.StringIO()
    w = csv.writer(text)
    code = lambda a: csv_text(codes.get(a, ""))
    if by == "account":
        totals = {}
        for j in journals:
            totals.setdefault(j["dr"], [0, 0])[0] += round(j["amount"] * 100)
            totals.setdefault(j["cr"], [0, 0])[1] += round(j["amount"] * 100)
        w.writerow(["Period end", "Account code", "Account", "Debit", "Credit"])
        for name, (dr, cr) in sorted(totals.items()):
            w.writerow([pe.isoformat(), code(name), name, f"{dr/100:.2f}", f"{cr/100:.2f}"])
    else:
        w.writerow(["Date", "Lease", "Account code", "Account", "Debit", "Credit", "Description"])
        for j in journals:
            amount = f"{j['amount']:.2f}"
            for name, dr, cr in ((j["dr"], amount, ""), (j["cr"], "", amount)):
                w.writerow([j["date"].isoformat(), csv_text(j["lease"]), code(name), name, dr, cr, j["text"]])
    return io.BytesIO(text.getvalue().encode("utf-8-sig"))


# ---------------------------------------------------------------- data
def default_data():
    y = date.today().year
    return {"settings": {"entity": "My Property Company", "currency": "USD",
                         "period_start": f"{y}-01-01", "period_end": f"{y}-12-31"}, "leases": []}


def load():
    data = json.loads(DATA_FILE.read_text("utf-8")) if DATA_FILE.exists() else default_data()
    for l in data["leases"]:  # fields added after the file was first saved
        l.setdefault("review_date", "")
        l.setdefault("review_type", "rent review")
    return data


def save(data):
    fd, tmp = tempfile.mkstemp(dir=DATA_FILE.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, DATA_FILE)


# ---------------------------------------------------------------- backups and log
BACKUP_NAME = re.compile(r"^lease_data-\d{8}-\d{6}-\d{6}-(auto|manual|upload)\.json$")
KEEP_AUTO, LOG_LIMIT = 30, 5 * 1024 * 1024
BACKUP_KINDS = {"auto": "Automatic", "manual": "Manual", "upload": "Uploaded file"}


def backup_dir():
    return DATA_FILE.parent / "backups"


def log_file():
    return DATA_FILE.with_name("lease_manager.log")


def log(action, detail=""):
    """One line per event: time, action, detail. Lease IDs and descriptions only, no amounts. Never stops the app."""
    try:
        clean_text = lambda t, n: re.sub(r"\s+", " ", str(t)).strip()[:n]
        f = log_file()
        if f.exists() and f.stat().st_size > LOG_LIMIT:
            f.replace(f.with_name("lease_manager.old.log"))
        with open(f, "a", encoding="utf-8") as out:
            out.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}\t{clean_text(action, 30)}\t{clean_text(detail, 300)}\n")
    except OSError:
        pass


def read_log(limit=None):
    try:
        lines = log_file().read_text("utf-8", errors="replace").splitlines()
    except OSError:
        return []
    rows = [(l.split("\t") + ["", ""])[:3] for l in lines if l.strip()]
    return rows[::-1][:limit]


def envelope(data, reason, kind):
    return {"app": "lease_manager", "format": 1, "saved": datetime.now().isoformat(timespec="seconds"),
            "reason": reason, "kind": kind, "data": data}


def current_data():
    return json.loads(DATA_FILE.read_text("utf-8")) if DATA_FILE.exists() else default_data()


def write_backup(env, kind):
    folder = backup_dir()
    folder.mkdir(exist_ok=True)
    name = f"lease_data-{datetime.now():%Y%m%d-%H%M%S-%f}-{kind}.json"
    fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(env, f, indent=1)
    os.replace(tmp, folder / name)
    return name


def make_backup(reason, kind="auto"):
    """Copy the data into the backups folder; automatic ones are trimmed to the newest KEEP_AUTO."""
    name = write_backup(envelope(current_data(), reason, kind), kind)
    old = sorted(f for f in backup_dir().glob("lease_data-*-auto.json") if BACKUP_NAME.match(f.name))
    for f in old[:-KEEP_AUTO]:
        f.unlink(missing_ok=True)
    return name


def check_backup(raw):
    """Validate a backup file or an older plain data file; returns (envelope, data) or raises ValueError."""
    bad = ValueError("This is not a valid Lease Manager backup file.")
    if len(raw) > 50 * 1024 * 1024:
        raise ValueError("The file is too large to be a backup.")
    try:
        doc = json.loads(raw.decode("utf-8-sig"))
        env = doc if isinstance(doc, dict) and doc.get("app") == "lease_manager" and "data" in doc else \
            envelope(doc, "Plain data file", "upload")
        data = env["data"]
        st = data["settings"]
        if not (isinstance(data["leases"], list) and all(isinstance(st.get(k), str) for k in ("entity", "currency", "period_start", "period_end"))):
            raise bad
        ids = [l["id"] for l in data["leases"]]
        if len(set(ids)) != len(ids) or not all(isinstance(i, str) and i for i in ids):
            raise bad
        check_period(pdate(st["period_start"]), pdate(st["period_end"]))
        for l in data["leases"]:
            l.setdefault("review_date", "")
            l.setdefault("review_type", "rent review")
        run_all(data["leases"])
        if data.get("logo"):
            PILImage.open(io.BytesIO(base64.b64decode(data["logo"]))).verify()
        if not isinstance(data.get("accounts", {}), dict) or not isinstance(data.get("signoff", {}), dict):
            raise bad
        con = data.get("contracts", {})
        if not isinstance(con, dict) or not all(isinstance(v, list) and all(isinstance(e, dict) and isinstance(e.get("file"), str) for e in v)
                                                for v in con.values()):
            raise bad
    except Exception as e:
        raise bad from e
    return env, data


# ---------------------------------------------------------------- contract copies
CONTRACT_TYPES = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".png", ".jpg", ".jpeg", ".txt", ".msg", ".eml")
CONTRACT_MAX = 25 * 1024 * 1024


def contracts_dir():
    return DATA_FILE.with_name("contracts")


def safe_part(text):
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in str(text))[:80].lstrip(".") or "file"


def contract_list(data, lid):
    return data.get("contracts", {}).get(lid, [])


def contract_path(lid, entry):
    return contracts_dir() / safe_part(lid) / safe_part(Path(entry["file"]).name)


def retire(path, label):
    """Move a contract copy to contracts/_deleted instead of erasing it."""
    if path.is_file():
        trash = contracts_dir() / "_deleted"
        trash.mkdir(parents=True, exist_ok=True)
        dest = trash / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{safe_part(label)}-{path.name}"
        shutil.move(str(path), str(dest))


def add_contract(lid, source, note=""):
    """Keep a copy of a contract file for a lease in the contracts folder."""
    data = load()
    if lid not in [l["id"] for l in data["leases"]]:
        raise ValueError(f"Lease {lid} was not found")
    src = Path(source)
    if src.suffix.lower() not in CONTRACT_TYPES:
        raise ValueError("Choose a PDF, Word, Excel, picture, text or email file.")
    if not src.is_file():
        raise ValueError("The file could not be found.")
    size = src.stat().st_size
    if size == 0 or size > CONTRACT_MAX:
        raise ValueError("The file is empty." if size == 0 else "The file is larger than 25 MB.")
    folder = contracts_dir() / safe_part(lid)
    folder.mkdir(parents=True, exist_ok=True)
    stored = f"{datetime.now():%Y%m%d-%H%M%S}-{safe_part(src.name)}"
    n = 1
    while (folder / stored).exists():
        n += 1
        stored = f"{datetime.now():%Y%m%d-%H%M%S}-{n}-{safe_part(src.name)}"
    shutil.copy2(src, folder / stored)
    entry = dict(file=stored, original=src.name[:150], added=datetime.now().isoformat(timespec="seconds"), size=size, note=note[:200])
    data.setdefault("contracts", {}).setdefault(lid, []).append(entry)
    save(data)
    log("Contract", f"{lid}: {entry['original']} attached")
    return entry


def remove_contract(lid, file):
    data = load()
    kept = [e for e in contract_list(data, lid) if e["file"] != file]
    gone = [e for e in contract_list(data, lid) if e["file"] == file]
    if not gone:
        raise ValueError("That contract was not found.")
    retire(contract_path(lid, gone[0]), lid)
    data["contracts"][lid] = kept
    if not kept:
        del data["contracts"][lid]
    save(data)
    log("Contract", f"{lid}: {gone[0]['original']} removed (copy kept in contracts/_deleted)")


def retire_contracts(data, ids):
    """Called when leases are deleted: their contract copies move to contracts/_deleted."""
    for lid in ids:
        for e in data.get("contracts", {}).pop(lid, []):
            retire(contract_path(lid, e), lid)


def list_backups():
    out = []
    for f in sorted(backup_dir().glob("lease_data-*.json"), reverse=True) if backup_dir().exists() else []:
        if not BACKUP_NAME.match(f.name):
            continue
        try:
            env = json.loads(f.read_text("utf-8"))
            out.append(dict(name=f.name, saved=env["saved"].replace("T", " ")[:16], reason=env.get("reason", ""),
                            kind=f.name.rsplit("-", 1)[1][:-5], leases=len(env["data"]["leases"])))
        except (OSError, ValueError, KeyError, AttributeError):
            continue
    return out


def sample_data():
    base = dict(asset_class="Office", freq="1", timing="advance", counterparty="Sample Holdings")
    L = lambda **k: clean({**base, **k})
    leases = [
        L(id="L-018", role="lessee", property="North Yard", unit="Warehouse B", asset_class="Warehouse",
          start="2025-01-01", end="2029-12-31", rent=25000, esc=3, free=2, rate=6, idc=15000, restoration=40000, review_date="2027-01-01", review_type="index reset",
          changes=[{"type": "review", "date": "2026-01-01", "rent": 27000, "remarks": "CPI reset"}]),
        L(id="L-014", role="lessee", property="Harbour Tower", unit="Floor 6", start="2024-04-01", end="2029-03-31",
          rent=18000, freq="3", rate=5.5, incentive=20000,
          changes=[{"type": "term", "date": "2026-04-01", "end": "2031-03-31", "rate": 6.25}]),
        L(id="L-021", role="lessee", property="City Point", unit="Kiosk 2", asset_class="Retail",
          start="2026-03-01", end="2027-02-28", rent=1500, exemption="short-term"),
        L(id="R-007", role="lessor", property="Palm Court", unit="Shop 3", asset_class="Retail",
          start="2025-07-01", end="2030-06-30", rent=9000, esc=4, free=3, idc=6000, deposit=27000, review_date="2027-01-01",
          remarks="Anchor tenant; rent review due"),
        L(id="R-022", role="lessor", property="Harbour Tower", unit="Floor 6 (part)", start="2025-01-01",
          end="2029-03-31", rent=8000, timing="arrears", classification="finance", head_lease="L-014",
          share=40, rate=6),
        L(id="R-030", role="lessor", property="East Park", unit="Unit 1", asset_class="Warehouse",
          start="2025-01-01", end="2034-12-31", rent=12000, freq="12", classification="finance",
          fair_value=1100000, carrying=900000, residual=80000, rate=0),
    ]
    data = default_data()
    data["settings"].update(entity="Sample entity", period_start="2026-01-01", period_end="2026-12-31")
    data["leases"] = leases
    return data


SHORT = {k: LABEL[k].split(" (")[0] for k in FIELDS}
CHANGE_COLS = ["lease", "type", "date", "rent", "end", "rate", "pct", "fee", "amount", "remarks"]
CHANGE_NEEDS = {"review": "date, rent", "term": "date, end (and rate for a lease where we are the lessee)",
                "space": "date, and space given up % or a new end date (and rate for a lessee lease)", "end": "date (fee is optional)",
                "variable": "date, amount", "impairment": "date, amount (lessee leases only)"}
NEEDED = {"id": "Always", "role": "Always", "start": "Always", "end": "Always", "rent": "Always",
          "rate": "Lessee leases (not exempt). Finance lessor: enter it or the fair value",
          "fair_value": "Finance lessor, when the rate is 0", "carrying": "Finance lessor, not a sublease",
          "head_lease": "Subleases only", "share": "Finance subleases only", "classification": "Lessor leases",
          "exemption": "Lessee leases"}
EXAMPLE = dict(id="L-001", role="lessee", property="Harbour Tower", unit="Floor 6", counterparty="Landlord Ltd",
               asset_class="Office", start="2026-01-01", end="2030-12-31", rent=25000, freq=1, timing="advance", esc=3,
               free=0, rate=6, exemption="none", incentive=0, idc=0, restoration=0, deposit=0, classification="operating",
               fair_value=0, carrying=0, residual=0, head_lease="", share=0, remarks="Any note", review_date="2027-01-01",
               review_type="rent review")
IMPORT_LIMIT, IMPORT_BYTES = 2000, 5 * 1024 * 1024


def template_xlsx():
    wb = Workbook()
    ws = wb.active
    ws.title = "Leases"
    header(ws, 1, FIELDS, 16)
    ws.freeze_panes = "B2"
    for j, k in enumerate(FIELDS, 1):
        col = CL(j)
        if k in CHOICE:
            dv = DataValidation(type="list", formula1='"' + ",".join(CHOICE[k]) + '"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"{col}2:{col}{IMPORT_LIMIT + 1}")
        if k in ("start", "end", "review_date"):
            for r in range(2, 202):
                ws.cell(r, j).number_format = "yyyy-mm-dd"
    ch = wb.create_sheet("Changes")
    header(ch, 1, CHANGE_COLS, 16)
    ch.freeze_panes = "A2"
    dv = DataValidation(type="list", formula1='"' + ",".join(CHANGE_NEEDS) + '"', allow_blank=True)
    ch.add_data_validation(dv)
    dv.add(f"B2:B{IMPORT_LIMIT + 1}")
    for r in range(2, 202):
        ch.cell(r, 3).number_format = ch.cell(r, 5).number_format = "yyyy-mm-dd"
    h = wb.create_sheet("Help")
    for i, (w, t) in enumerate([(18, "Column"), (52, "Meaning"), (34, "Allowed values"), (22, "Example"), (48, "Needed")], 1):
        h.column_dimensions[CL(i)].width = w
        c = put(h, 1, i, t, fill=HEAD)
        c.font = Font(bold=True, color="FFFFFF")
    r = 2
    for k in FIELDS:
        kind = " / ".join(CHOICE[k]) if k in CHOICE else ("date, YYYY-MM-DD" if k in ("start", "end", "review_date") else
                                                           ("number" if k in NUM else "text"))
        for i, v in enumerate([k, LABEL[k], kind, EXAMPLE[k], NEEDED.get(k, "Optional")], 1):
            put(h, r, i, v)
        r += 1
    r += 1
    put(h, r, 1, "Changes sheet (optional)", bold=True)
    put(h, r + 1, 1, "Add one row per change. The lease must also be in the Leases sheet of this file.")
    put(h, r + 2, 1, "Columns: " + ", ".join(CHANGE_COLS) + ". Dates for rent, term and space changes must be the first day of a payment period.")
    for i, (k, v) in enumerate(CHANGE_NEEDS.items(), r + 3):
        put(h, i, 1, k)
        put(h, i, 2, "Needs: " + v)
    put(h, r + 10, 1, "CSV files: only the Leases sheet can be imported. Use the same column names in the first row.")
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return out


def template_csv():
    return io.BytesIO((",".join(FIELDS) + "\n").encode("utf-8-sig"))


def read_sheet(table, keys, labels=None):
    """Header row to column keys (a key or its label is accepted); returns rows and the ignored column names."""
    head = [str(h).strip() if h is not None else "" for h in (table[0] if table else [])]
    lookup = {k.lower(): k for k in keys}
    lookup.update({labels[k].lower(): k for k in keys if labels and k in labels})
    cols = [lookup.get(h.lower()) for h in head]
    rows = [(n, {c: v for c, v in zip(cols, row) if c}) for n, row in enumerate(table[1:], 2)
            if any(v not in (None, "") for v in row)]
    return cols, rows, [h for h, c in zip(head, cols) if c is None and h]


def import_tables(raw, filename):
    """The Leases rows and optional Changes rows of an uploaded .xlsx or .csv file."""
    name = (filename or "").lower()
    if len(raw) > IMPORT_BYTES:
        raise ValueError("The file is larger than 5 MB.")
    if name.endswith(".xls"):
        raise ValueError("Old .xls files are not supported. Save the file as .xlsx or .csv.")
    if name.endswith(".csv"):
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
        first = text.splitlines()[0] if text.strip() else ""
        tables = {"Leases": list(csv.reader(io.StringIO(text), delimiter=max(",;\t", key=first.count)))}
    elif name.endswith(".xlsx"):
        try:
            wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            names = wb.sheetnames
        except Exception:
            raise ValueError("The file could not be read as an Excel workbook.")
        if "Leases" not in names:
            raise ValueError("The file needs a sheet named 'Leases'. Download the template and use it.")
        tables = {}
        for n in ("Leases", "Changes"):
            if n in names:
                tables[n] = []
                for row in wb[n].iter_rows(values_only=True):
                    tables[n].append(list(row))
                    if len(tables[n]) > IMPORT_LIMIT * 10:
                        raise ValueError("The sheet has too many rows.")
    else:
        raise ValueError("Choose an .xlsx or .csv file.")
    cols, lease_rows, ignored = read_sheet(tables["Leases"], FIELDS, LABEL)
    if missing := {"id", "role", "start", "end", "rent"} - set(cols):
        raise ValueError("The Leases sheet is missing these columns: " + ", ".join(sorted(missing)))
    if len(lease_rows) > IMPORT_LIMIT:
        raise ValueError(f"The file has {len(lease_rows)} leases. Import at most {IMPORT_LIMIT} at a time.")
    if not lease_rows:
        raise ValueError("The Leases sheet has no rows to import.")
    notices = [f"Columns not recognised and ignored: {', '.join(ignored)}"] if ignored else []
    change_rows = []
    if "Changes" in tables:
        ccols, change_rows, cignored = read_sheet(tables["Changes"], CHANGE_COLS)
        if change_rows and not {"lease", "type", "date"} <= set(ccols):
            raise ValueError("The Changes sheet needs the columns lease, type and date.")
        if cignored:
            notices.append(f"Changes columns not recognised and ignored: {', '.join(cignored)}")
    return lease_rows, change_rows, notices


def show_value(k, v):
    if isinstance(v, float):
        return f"{v:,.2f}".rstrip("0").rstrip(".")
    return str(v) if v != "" else "(blank)"


def import_preview(raw, filename, data, mode="update", valid_only=False):
    """Check an upload without saving anything. Returns the rows, what would happen, and the new data if it may be imported."""
    lease_rows, change_rows, notices = import_tables(raw, filename)
    existing = {l["id"]: l for l in data["leases"]}
    pe = pdate(data["settings"]["period_end"])
    rows, good, seen = [], {}, set()
    for n, raw_l in lease_rows:
        entry = dict(n=n, id=str(raw_l.get("id") or "").strip(), action="Error", detail=[], liab=0.0, rou=0.0, ni=0.0)
        rows.append(entry)
        try:
            l = clean(raw_l)
            if l["id"] in seen:
                raise ValueError("this Lease ID appears twice in the file")
            seen.add(l["id"])
            old = existing.get(l["id"])
            if old and mode == "add":
                entry.update(action="Skipped", detail=["Already exists, left unchanged"])
                continue
            if old:
                l["changes"] = copy.deepcopy(old["changes"])
                diff = [f"{SHORT[k]}: {show_value(k, old[k])} → {show_value(k, l[k])}" for k in FIELDS if k != "id" and old[k] != l[k]]
                entry.update(action="Update", detail=(diff[:6] + [f"and {len(diff) - 6} more changes"] if len(diff) > 6 else diff) or ["No changes to the terms"])
            else:
                entry.update(action="New", detail=[])
            good[l["id"]] = l
        except ValueError as e:
            entry["detail"] = [str(e)]
    by_id = {r["id"]: r for r in rows}

    def blank(v):
        return "" if v is None else (v.date().isoformat() if isinstance(v, datetime) else str(v).strip())

    changes = []
    for n, c in sorted(change_rows, key=lambda t: (str(t[1].get("lease") or ""), _safe_date(t[1].get("date")), t[0])):
        lid = str(c.get("lease") or "").strip()
        entry = dict(n=n, lease=lid, status="Error", text="")
        changes.append(entry)
        l = good.get(lid)
        if l is None:
            row = by_id.get(lid)
            entry.update(status="Skipped" if row and row["action"] == "Skipped" else "Error",
                         text="Lease is already in the app and not being updated" if row and row["action"] == "Skipped" else
                         ("The lease row in the Leases sheet has an error" if row else "This lease is not in the Leases sheet"))
            continue
        try:
            f = {k: blank(c.get(k)) for k in CHANGE_COLS[1:]}
            f["type"] = f["type"].lower()
            if f["type"] not in CHANGE_TYPES:
                raise ValueError("type must be one of " + ", ".join(CHANGE_TYPES))
            f["date"] = pdate(f["date"]).isoformat()
            if f["end"]:
                f["end"] = pdate(f["end"]).isoformat()
            rec = read_change(l, f)
            label = f"{CHANGE_TYPES[rec['type']]} on {rec['date']}"
            if any(x["type"] == rec["type"] and x["date"] == rec["date"] for x in l["changes"]):
                entry.update(status="Skipped", text=f"{label}: already recorded")
            else:
                l["changes"].append(rec)
                entry.update(status="Add", text=label)
        except (ValueError, KeyError, OverflowError, StopIteration) as e:
            entry["text"] = str(e) or "This change cannot be applied"

    def assemble(ids):
        out = copy.deepcopy(data)
        pos = {l["id"]: i for i, l in enumerate(out["leases"])}
        for lid in ids:
            if lid in pos:
                out["leases"][pos[lid]] = copy.deepcopy(good[lid])
            else:
                out["leases"].append(copy.deepcopy(good[lid]))
        return out

    def drop(lid, why):
        good.pop(lid, None)
        by_id[lid].update(action="Error", detail=[why])
        for ch in changes:
            if ch["lease"] == lid and ch["status"] != "Skipped":
                ch.update(status="Error", text=why)

    try:
        run_all(assemble(good)["leases"])
    except (ValueError, KeyError, StopIteration, OverflowError):
        others = list(good.values()) + [e for i, e in existing.items() if i not in good]
        for lid in list(good):
            part = {m["id"]: m for m in [good[lid], good.get(good[lid]["head_lease"]) or existing.get(good[lid]["head_lease"]),
                                         *[m for m in others if m["head_lease"] == lid]] if m}
            try:
                run_all(list(part.values()))
            except (ValueError, KeyError, StopIteration, OverflowError) as e:
                drop(lid, str(e) or "This lease cannot be calculated")
        try:
            run_all(assemble(good)["leases"])
        except (ValueError, KeyError, StopIteration, OverflowError) as e:
            raise ValueError(f"The leases in this file cannot be combined with your existing leases: {e}")
    final = assemble(good)
    results = {x["lease"]["id"]: x for x in run_all(final["leases"])}
    for r in rows:
        x = results.get(r["id"]) if r["action"] in ("New", "Update") else None
        if x:
            r.update(liab=balance_at(x, "liab", pe), rou=balance_at(x, "rou", pe), ni=balance_at(x, "ni", pe))
    count = lambda a: sum(1 for r in rows if r["action"] == a)
    bad = count("Error") + sum(1 for c in changes if c["status"] == "Error")
    added = sum(1 for c in changes if c["status"] == "Add")
    importable = count("New") + count("Update") > 0 and (valid_only or not bad)
    return dict(rows=rows, changes=changes, notices=notices, new=final if importable else None, valid_only=valid_only,
                counts=dict(new=count("New"), update=count("Update"), skipped=count("Skipped"), errors=bad, changes=added,
                            total=len(rows)), figures=bool(results))


def _safe_date(v):
    try:
        return pdate(v)
    except (ValueError, TypeError):
        return date.max


# ---------------------------------------------------------------- web app
app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
app.jinja_env.filters["money"] = money

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{title}} - Lease Manager</title><style>
*{box-sizing:border-box}body{margin:0;display:flex;flex-wrap:wrap;min-height:100vh;background:#f4f6fa;color:#17233b;font:14px 'IBM Plex Sans',system-ui,sans-serif}
nav{width:216px;flex-grow:1;background:#152c4c;padding:20px 12px}nav b{display:block;color:#fff;font-size:17px;padding:0 12px 16px}
nav a{display:block;padding:12px;border-radius:8px;color:#c5d2e6;text-decoration:none}nav a.on{background:#26456e;color:#fff;font-weight:600}
main{flex:999 1 640px;min-width:0;padding:26px 30px}h1{margin:0 0 4px;font-size:25px}h2{font-size:16px;margin:0 0 12px}
a{color:#1d5a9e}.sub{color:#52607a;margin-bottom:18px}.card{background:#fff;border:1px solid #dde3ec;border-radius:10px;padding:18px;margin-bottom:16px;overflow-x:auto}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}.kpi b{display:block;font-size:26px}.kpi span{color:#52607a;font-size:13px}
table{width:100%;border-collapse:collapse}th,td{padding:8px;border-bottom:1px solid #e6eaf1;text-align:left}.num td+td,.num th+th{text-align:right}
th{font-size:12px;color:#52607a}label{display:block;font-size:13px;font-weight:500}
input,select,textarea{width:100%;min-height:42px;margin-top:5px;border:1px solid #b7c1d3;border-radius:8px;padding:8px 10px;font:inherit;background:#fff}
button,.btn{display:inline-block;min-height:42px;padding:11px 18px;border-radius:8px;border:1px solid #1d5a9e;background:#1d5a9e;color:#fff;font:600 14px inherit;text-decoration:none;cursor:pointer}
.alt{background:#fff;color:#1d5a9e}.msg{padding:12px 14px;border-radius:8px;background:#fdf0d5;color:#6b4200;margin-bottom:14px}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}</style>
<nav>{% if logo %}<img src="{{url_for('logo')}}?v={{logo}}" alt="{{st.entity}} logo" style="display:block;max-width:100%;max-height:80px;background:#fff;border-radius:8px;padding:6px;margin:0 0 12px">{% endif %}<b>Lease Manager</b>{% for p,n in [('dashboard','Dashboard'),('leases','Leases'),('disclosures','Disclosures'),('reports','Reports and export'),('importer','Import data'),('backup_page','Backup and log'),('settings','Settings')] %}
<a href="{{url_for(p)}}" class="{{'on' if request.endpoint==p}}">{{n}}</a>{% endfor %}</nav><main><h1>{{title}}</h1>
<div class="sub">{{st.entity}} &middot; {{st.period_start}} to {{st.period_end}} &middot; {{st.currency}}</div>
{% for m in get_flashed_messages() %}<div class="msg" role="alert">{{m}}</div>{% endfor %}{{body|safe}}</main></html>"""


def page(title, tpl, **kw):
    data = load()
    st = data["settings"]
    logo_version = len(data.get("logo") or "")
    body = render_template_string(tpl, st=st, has_logo=bool(logo_version), csrf=session.setdefault("csrf", secrets.token_hex(16)), **kw)
    return render_template_string(PAGE, title=title, body=body, st=st, logo=logo_version)


@app.before_request
def protect():
    if request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
        abort(403)
    if request.method == "POST" and not secrets.compare_digest(request.form.get("csrf", ""), session.get("csrf", "-")):
        abort(400, "Your session expired. Go back and reload the page.")


def attention(results, today, days=90):
    """Lease ends and reviews due soon; a review stays listed until a change on or after its date is applied."""
    out, limit = [], today + timedelta(days=days)
    for x in results:
        l = x["lease"]
        name = f"{l['property']} {l['unit']}"
        if today <= x["final"] <= limit:
            out.append((x["final"], l["id"], name, l["role"], "Lease ends", False))
        if l.get("review_date"):
            due = pdate(l["review_date"])
            done = any(c["type"] in ("review", "term", "space", "end") and pdate(c["date"]) >= due for c in l["changes"])
            if due <= limit and not done and x["final"] >= today:
                out.append((due, l["id"], name, l["role"], l["review_type"].capitalize(), due < today))
    return sorted(out)


def computed(data=None):
    data = data or load()
    st = data["settings"]
    return data, run_all(data["leases"]), pdate(st["period_start"]), pdate(st["period_end"])


@app.route("/")
def dashboard():
    data, res, ps, pe = computed()
    rep = report(res, ps, pe)
    today = date.today()
    mat = rep["maturity"]["lessee"]
    count = {k: sum(1 for x in res if x["kind"] == k and status(x, pe) == "Active") for k in ("lessee", "finance", "operating")}
    h = rep["heads"]
    cards = [("Lease liabilities", h["liab"], f"Current {money(h['current'])} \u00b7 Non-current {money(h['noncurrent'])}"),
             ("Right-of-use assets", h["rou"], f"Leases as lessee: {count['lessee']}"),
             ("Net investment in leases", h["ni"], f"Finance leases granted: {count['finance']}"),
             ("Operating lease income, period", h["income"], f"Operating leases granted: {count['operating']}")]
    return page("Dashboard", """
{% if not res %}<div class="card"><h2>No leases yet</h2><div class="row"><a class="btn" href="{{url_for('lease_form')}}">Add a lease</a>
<a class="btn alt" href="{{url_for('importer')}}">Import data</a></div></div>{% else %}
<div class="row" style="justify-content:flex-end;margin-bottom:14px"><a class="btn alt" href="{{url_for('settings')}}">Change period</a>
<a class="btn alt" href="{{url_for('reports')}}">Export</a><a class="btn" href="{{url_for('lease_form')}}">Add lease</a></div>
<div class="grid">{% for t,v,note in cards %}<div class="card kpi"><span>{{t}}</span><b>{{v|money}}</b><span>{{note}}</span></div>{% endfor %}</div>
<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(360px,1fr))">
<div class="card"><h2>Lease liability movement</h2><table class="num">{% set m = rep.movements[0] %}
<tr><td>Opening</td><td>{{m[4]|sum(attribute='1')|money}}</td></tr>{% for n in m[3] %}<tr><td>{{n}}</td><td>{{m[4]|sum(attribute=loop.index0+2)|money}}</td></tr>{% endfor %}
<tr><th>Closing</th><th>{{h.liab|money}}</th></tr></table></div>
<div class="card"><h2>Right-of-use asset movement</h2><table class="num">{% set m = rep.movements[1] %}
<tr><td>Opening</td><td>{{m[4]|sum(attribute='1')|money}}</td></tr>{% for n in m[3] %}<tr><td>{{n}}</td><td>{{m[4]|sum(attribute=loop.index0+2)|money}}</td></tr>{% endfor %}
<tr><th>Closing</th><th>{{h.rou|money}}</th></tr></table></div>
<div class="card" style="grid-column:1 / -1"><h2>Payments due after period end (as lessee)</h2>{% set top = mat|max %}{% for n in buckets %}{% set v = mat[loop.index0] %}
<div style="display:flex;align-items:center;gap:10px;margin:12px 0"><span style="width:90px;color:#52607a">{{n}}</span>
<div style="flex:1"><div style="width:{{(v / top * 100) if top else 0}}%;height:16px;background:#2f6bb0;border-radius:3px"></div></div>
<span style="width:80px;text-align:right">{{v|money}}</span></div>{% endfor %}
<p style="color:#52607a">Undiscounted total {{mat|sum|money}} less finance charges {{(mat|sum - h.liab)|money}} = liability {{h.liab|money}}</p></div></div>
<div class="card"><h2>Needs attention in the next 90 days</h2>{% if soon %}<table><tr><th>Lease</th><th>Property</th><th>Role</th><th>Event</th><th>Date</th><th>Action</th></tr>
{% for d,i,p,r,e,late in soon %}<tr><td><a href="{{url_for('lease_view', lid=i)}}">{{i}}</a></td><td>{{p}}</td><td>{{r}}</td><td>{{e}}</td><td>{{d}}{% if late %} <b style="color:#8a3b00">Overdue</b>{% endif %}</td>
<td><a href="{{url_for('change', lid=i)}}">{{'Decide renewal' if e=='Lease ends' else 'Enter new rent'}}</a></td></tr>{% endfor %}</table>{% else %}<p>Nothing due.</p>{% endif %}
<p style="color:#52607a">Counted from today, {{today}}.</p></div>{% endif %}""",
                res=res, rep=rep, h=h, cards=cards, mat=mat, buckets=BUCKETS, today=today,
                soon=attention(res, today))


def role_label(x):
    role = x["lease"]["role"].capitalize()
    return role if x["kind"] == "lessee" else f"{role} ({x['kind']})"


def lease_rows(results, ps, pe, args):
    """Register rows at period end, narrowed by the search box and filters."""
    q = args.get("q", "").strip().lower()
    rows = []
    for x in results:
        l = x["lease"]
        row = dict(l=l, id=l["id"], role=role_label(x), place=f"{l['property']} {l['unit']}".strip(), end=x["final"],
                   review=l["review_date"], rent=l["rent"], rou=balance_at(x, "rou", pe), liab=balance_at(x, "liab", pe),
                   ni=balance_at(x, "ni", pe), status=status(x, pe), remarks=l["remarks"])
        in_period = [r for r in x["rows"] if ps <= r["date"] <= pe]
        cash = sum(r["cash"] for r in in_period)
        rate = x["rate"]
        for r in x["rows"]:  # rate in force at period end
            if r["date"] > pe:
                break
            rate = r["rate"] if r["new_rate"] is None else r["new_rate"]
        row.update(ibr=rate if x["kind"] in ("lessee", "finance") else None,
                   paid=cash if l["role"] == "lessee" else 0, received=cash if l["role"] == "lessor" else 0,
                   interest=sum(r["liab_int"] for r in in_period), dep=-sum(r["rou_dep"] for r in in_period))
        text = " ".join(str(l[k]) for k in ("id", "property", "unit", "counterparty", "remarks")).lower()
        if (q in text and args.get("role", "") in ("", l["role"]) and args.get("status", "") in ("", row["status"])
                and args.get("property", "") in ("", l["property"])):
            rows.append(row)
    return rows


@app.route("/leases")
def leases():
    data, res, ps, pe = computed()
    rows = lease_rows(res, ps, pe, request.args)
    totals = {k: sum(r[k] for r in rows) for k in ("paid", "received", "interest", "dep", "rou", "liab", "ni")}
    return page("Leases", """<form class="row" style="margin-bottom:14px;align-items:flex-end">
<label style="width:220px">Search<input name="q" value="{{a.get('q','')}}" placeholder="ID, property, tenant, remarks"></label>
<label style="width:130px">Role<select name="role"><option value="">All</option>{% for v in ['lessee','lessor'] %}<option value="{{v}}" {{'selected' if a.get('role')==v}}>{{v|capitalize}}</option>{% endfor %}</select></label>
<label style="width:150px">Status<select name="status"><option value="">All</option>{% for v in ['Active','Not started','Expired','Terminated'] %}<option {{'selected' if a.get('status')==v}}>{{v}}</option>{% endfor %}</select></label>
<label style="width:190px">Property<select name="property"><option value="">All</option>{% for v in properties %}<option {{'selected' if a.get('property')==v}}>{{v}}</option>{% endfor %}</select></label>
<button>Apply</button><a class="btn alt" href="{{url_for('leases')}}">Clear</a></form>
<div class="row" style="justify-content:space-between;margin-bottom:12px"><span>{{rows|length}} of {{count}} leases &middot; balances at {{pe}}</span>
<span class="row"><a class="btn alt" href="{{url_for('export_list', **a)}}">Export this list to Excel</a><a class="btn" href="{{url_for('lease_form')}}">Add lease</a></span></div>
<style>.reg{font-size:12.5px}.reg th,.reg td{padding:8px 4px;vertical-align:top}.reg th{font-size:11.5px}.reg .n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.reg small{display:block;color:#52607a;font-size:11.5px}.reg .k{white-space:nowrap}.reg tfoot td{font-weight:700;border-top:2px solid #152c4c}</style>
<div class="card" style="padding:12px"><table class="reg"><thead><tr><th>Lease</th><th>Property</th><th>End and review</th><th class="n">IBR or<br>rate %</th><th class="n">Lease<br>payments</th><th class="n">Finance<br>cost</th><th class="n">Depreci-<br>ation</th><th class="n">Right-of-<br>use asset</th><th class="n">Lease<br>liability</th><th class="n">Net invest-<br>ment</th></tr></thead><tbody>
{% for r in rows %}<tr><td class="k"><a href="{{url_for('lease_view', lid=r.id)}}">{{r.id}}</a>{% if r.remarks %} <abbr title="{{r.remarks}}" style="background:#fdf0d5;border-radius:4px;padding:1px 4px;font-size:10.5px;text-decoration:none">Note</abbr>{% endif %}<small>{{r.role}}</small><small>{{r.status}}</small><small><a href="{{url_for('change', lid=r.id)}}">Change</a> &middot; <a href="{{url_for('lease_form', lid=r.id)}}">Edit</a> &middot; <a href="{{url_for('delete', lid=r.id)}}" style="color:#a01222">Delete</a></small></td>
<td>{{r.place}}<small>{{r.l.counterparty}}</small><small>Rent {{r.rent|money}} a month</small></td><td class="k">{{r.end}}{% if r.review %}<small>Review {{r.review}}</small>{% endif %}</td>
<td class="n">{{'%.2f'|format(r.ibr*100) if r.ibr is not none else '-'}}</td><td class="n">{% if r.l.role=='lessor' %}{{r.received|money}}<small>received</small>{% else %}{{r.paid|money}}{% endif %}</td>
<td class="n">{{r.interest|money}}</td><td class="n">{{r.dep|money}}</td><td class="n">{{r.rou|money}}</td><td class="n">{{r.liab|money}}</td><td class="n">{{r.ni|money}}</td></tr>
{% else %}<tr><td colspan="10">No leases match.</td></tr>{% endfor %}</tbody>
{% if rows %}<tfoot><tr><td colspan="4">Total of leases shown</td><td class="n">{{t.paid|money}}<small>paid</small>{{t.received|money}}<small>received</small></td><td class="n">{{t.interest|money}}</td><td class="n">{{t.dep|money}}</td><td class="n">{{t.rou|money}}</td><td class="n">{{t.liab|money}}</td><td class="n">{{t.ni|money}}</td></tr></tfoot>{% endif %}</table>
<p style="color:#52607a;margin-bottom:0">Lease payments, finance cost and depreciation are for {{ps}} to {{pe}}. Balances and rates are at {{pe}}.</p></div>""",
                rows=rows, t=totals, a=request.args.to_dict(), count=len(res), ps=ps, pe=pe,
                properties=sorted({x["lease"]["property"] for x in res if x["lease"]["property"]}))


def register_xlsx(data, rows, ps, pe):
    """The lease register as an Excel file."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Leases"
    put(ws, 1, 1, f"{data['settings']['entity']} - lease register at {pe:%d %b %Y} ({data['settings']['currency']})", bold=True)
    put(ws, 2, 1, f"Payments, finance cost and depreciation are for {ps:%d %b %Y} to {pe:%d %b %Y}")
    header(ws, 3, ["Lease", "Role", "Property", "Counterparty", "Ends", "Next review", "Monthly rent", "IBR or rate",
                   "Lease payments paid", "Lease payments received", "Finance cost", "Depreciation",
                   "Right-of-use asset", "Lease liability", "Net investment", "Status", "Remarks"])
    ws.column_dimensions["Q"].width = 50
    for i, r in enumerate(rows, 4):
        values = [(r["id"], None), (r["role"], None), (r["place"], None), (r["l"]["counterparty"], None),
                  (r["end"], "dd-mmm-yyyy"), (pdate(r["review"]) if r["review"] else None, "dd-mmm-yyyy"),
                  (r["rent"], NUMF), (r["ibr"], "0.00%"), (r["paid"], NUMF), (r["received"], NUMF),
                  (r["interest"], NUMF), (r["dep"], NUMF), (r["rou"], NUMF), (r["liab"], NUMF), (r["ni"], NUMF),
                  (r["status"], None), (r["remarks"], None)]
        for j, (v, fmt) in enumerate(values, 1):
            put(ws, i, j, v, fmt)
    if rows:
        end = len(rows) + 3
        put(ws, end + 1, 1, "Total", bold=True)
        for j in range(9, 16):
            put(ws, end + 1, j, f"=SUM({CL(j)}4:{CL(j)}{end})", NUMF, bold=True)
    ws.freeze_panes = "B4"
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return out


@app.route("/leases/export")
def export_list():
    data, res, ps, pe = computed()
    rows = lease_rows(res, ps, pe, request.args)
    out = register_xlsx(data, rows, ps, pe)
    return send_file(out, as_attachment=True, download_name=f"Lease_register_{pe}.xlsx")


ASSET_CLASSES = ["Office", "Retail", "Warehouse", "Residential", "Land", "Other"]
CHOICE_TEXT = {"freq": {"1": "Monthly", "3": "Quarterly", "6": "Half-yearly", "12": "Yearly"},
               "timing": {"advance": "In advance", "arrears": "In arrears"},
               "exemption": {"none": "None", "short-term": "Short-term (12 months or less)", "low-value": "Low-value asset"},
               "classification": {"operating": "Operating lease", "finance": "Finance lease"},
               "review_type": {"rent review": "Rent review", "index reset": "Index reset"}}
# key: (label, which leases show it, required)
FORM = [
    ("1. Lease details", [("id", "Lease ID", "all", True), ("property", "Property", "all", False), ("unit", "Unit", "all", False),
                          ("counterparty", "Counterparty", "all", False), ("asset_class", "Asset class", "all", False)]),
    ("2. Term and payments", [("start", "Start date", "all", True), ("end", "End date", "all", True), ("rent", "Monthly rent", "all", True),
                              ("freq", "Paid", "all", False), ("timing", "Timing", "all", False),
                              ("esc", "Fixed increase % every 12 months", "all", False), ("free", "Rent-free months", "all", False),
                              ("review_date", "Next review date", "all", False), ("review_type", "Review type", "all", False)]),
    ("3. Accounting", [("exemption", "Exemption", "lessee", False), ("classification", "Classification", "lessor", False),
                       ("head_lease", "Sublease of", "lessor", False), ("share", "Share of head lease sublet %", "sublet", True),
                       ("rate", "IBR % a year", "rated", True), ("incentive", "Incentives received", "all", False),
                       ("idc", "Initial direct costs", "all", False), ("restoration", "Restoration cost at end", "restore", False),
                       ("deposit", "Security deposit held", "lessor", False), ("fair_value", "Fair value of the asset", "finance", False),
                       ("carrying", "Carrying amount of the asset", "owned", True),
                       ("residual", "Unguaranteed residual value", "finance", False)]),
]


def next_id(leases, prefix):
    used = [int(l["id"][2:]) for l in leases if l["id"].startswith(prefix) and l["id"][2:].isdigit()]
    return f"{prefix}{max(used, default=0) + 1:03d}"


def draft_lease(values, old, data):
    """Validate the form against the whole register without saving. Returns (lease, other leases, result)."""
    lease = clean({**values, "changes": old["changes"] if old else []})
    others = [l for l in data["leases"] if not (old and l["id"] == old["id"])]
    if old and lease["id"] != old["id"]:
        raise ValueError("The lease ID cannot be changed")
    if any(l["id"] == lease["id"] for l in others):
        raise ValueError("That lease ID is already used")
    return lease, others, run_all(others + [lease])[-1]


def preview_rows(x):
    l, start = x["lease"], pdate(x["lease"]["start"])
    year = [r for r in x["rows"] if r["date"] < add_months(start, 12)]
    add = lambda k: sum(r[k] for r in year)
    first, kind = x["rows"][0], x["kind"]
    if kind == "lessee":
        out = [("Lease liability at start", first["liab_add"]), ("Right-of-use asset at start", first["rou_add"]),
               ("Finance cost, first year", add("liab_int")), ("Depreciation, first year", -add("rou_dep"))]
    elif kind == "exempt":
        out = [("Lease expense, first year", -add("acc_pl"))]
    elif kind == "finance":
        out = [("Net investment at start", first["ni_add"]), ("Day-one gain or (loss)", first["gain"]),
               ("Finance income, first year", add("ni_int"))]
    else:
        out = [("Rental income, first year", add("acc_pl"))]
    out += [("Lease payments, first year" if l["role"] == "lessee" else "Receipts, first year", add("cash")),
            ("Total fixed payments over the term", sum(x["versions"][0]["pay"].values()))]
    return out


PREVIEW = """<h2>Preview before saving</h2>{% if error %}<p style="color:#8a3b00">{{error}}</p>{% elif rows %}
{% for t,v in rows %}<div style="display:flex;justify-content:space-between;gap:10px;padding:8px 0;border-bottom:1px solid #c9d9ee"><span>{{t}}</span><b>{{v|money}}</b></div>{% endfor %}
{% if kind=='finance' and not given_rate %}<p>Implicit rate {{'%.2f'|format(rate*100)}}%</p>{% endif %}{% else %}<p>Enter the dates and rent to see the effect.</p>{% endif %}"""


def preview_html(values, old, data):
    ctx = dict(rows=None, error=None, kind="", rate=0, given_rate=True)
    if all(values.get(k) for k in ("start", "end", "rent")):
        try:
            lease, _, res = draft_lease(values, old, data)
            ctx.update(rows=preview_rows(res), kind=res["kind"], rate=res["rate"], given_rate=lease["rate"] > 0)
        except (ValueError, KeyError, OverflowError, StopIteration) as e:
            ctx["error"] = str(e)
    return render_template_string(PREVIEW, **ctx)


@app.post("/leases/preview")
def lease_preview():
    data = load()
    old = next((l for l in data["leases"] if l["id"] == request.args.get("lid")), None)
    return preview_html({k: request.form.get(k, "") for k in FIELDS}, old, data)


@app.route("/leases/new", methods=["GET", "POST"])
@app.route("/leases/edit", methods=["GET", "POST"])
def lease_form():
    data = load()
    old = next((l for l in data["leases"] if l["id"] == request.args.get("lid")), None)
    ids = {"lessee": next_id(data["leases"], "L-"), "lessor": next_id(data["leases"], "R-")}
    if old:
        values = {k: (int(v) if isinstance(v, float) and v == int(v) else v) for k, v in old.items() if k in FIELDS}
        values = {k: ("" if k in NUM and v == 0 else v) for k, v in values.items()}
    else:
        values = {**{k: "" for k in FIELDS}, "role": "lessee", "id": ids["lessee"]}
    if request.method == "POST":
        values = {k: request.form.get(k, "") for k in FIELDS}
        try:
            lease, others, _ = draft_lease(values, old, data)
            if request.form.get("action") != "preview":
                data["leases"] = others + [lease]
                save(data)
                log("Edit" if old else "Add", f"Lease {lease['id']} ({lease['role']}) saved")
                flash(f"Lease {lease['id']} saved.")
                return redirect(url_for("lease_view", lid=lease["id"]))
        except (ValueError, KeyError, OverflowError, StopIteration) as e:
            flash(str(e))
    options = {k: list(v.items()) for k, v in CHOICE_TEXT.items()}
    classes = ASSET_CLASSES + ([values["asset_class"]] if values["asset_class"] not in ["", *ASSET_CLASSES] else [])
    options["asset_class"] = [("", "Choose")] + [(c, c) for c in classes]
    heads = [(l["id"], f"{l['id']} {l['property']} {l['unit']}") for l in data["leases"] if l["role"] == "lessee"]
    if values["head_lease"] and values["head_lease"] not in [h for h, _ in heads]:
        heads.append((values["head_lease"], values["head_lease"] + " (not found)"))
    options["head_lease"] = [("", "Not a sublease")] + heads
    return page("Edit lease" if old else "Add lease", """<style>
.seg{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:14px}.seg label{cursor:pointer}.seg input{position:absolute;opacity:0;width:1px;height:1px;min-height:0}
.seg span{display:inline-block;padding:11px 18px;border:1px solid #1d5a9e;border-radius:8px;color:#1d5a9e;font-weight:600;background:#fff}.seg input:checked+span{background:#1d5a9e;color:#fff}.seg input:focus-visible+span{outline:3px solid #f0b34a}
.req{color:#a33a00}[hidden]{display:none!important}</style>
<form method="post" id="lease" data-preview="{{url_for('lease_preview', lid=old_id)}}"><input type="hidden" name="csrf" value="{{csrf}}">
<div class="seg" role="radiogroup" aria-label="Our role"><b>We are the</b>{% for v,t in [('lessee','Lessee (we rent it)'),('lessor','Lessor (we let it)')] %}<label><input type="radio" name="role" value="{{v}}" {{'checked' if values.role==v}}><span>{{t}}</span></label>{% endfor %}</div>
<div style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start"><div style="flex:999 1 480px;min-width:0">
{% for title,fields in form %}<div class="card"><h2>{{title}}</h2><div class="grid">{% for k,text,show,need in fields %}<label data-show="{{show}}"><span data-label="{{k}}">{{text}}</span>{% if need %} <span class="req" aria-hidden="true">*</span>{% endif %}
{% if k in options %}<select name="{{k}}">{% for v,t in options[k] %}<option value="{{v}}" {{'selected' if values[k]|string==v}}>{{t}}</option>{% endfor %}</select>
{% elif k in ('start','end','review_date') %}<input type="date" name="{{k}}" value="{{values[k]}}" {{'required' if need}}>
{% else %}<input name="{{k}}" value="{{values[k]}}" {{'required' if need}} {{'readonly' if k=='id' and old_id}} {% if k not in ('id','property','unit','counterparty') %}inputmode="decimal"{% endif %}>{% endif %}</label>{% endfor %}</div></div>{% endfor %}
<div class="card"><label>Remarks or comments (optional)<textarea name="remarks" rows="3" maxlength="1000">{{values.remarks}}</textarea></label></div>
<p><span class="req">*</span> Required</p>
<div class="row"><button name="action" value="save">Save lease</button><button class="alt" name="action" value="preview" id="pv-button">Preview</button><a class="btn alt" href="{{cancel}}">Cancel</a></div></div>
<aside class="card" id="preview" aria-live="polite" style="flex:1 1 270px;background:#eaf1fa;border-color:#c9d9ee;position:sticky;top:16px">{{preview|safe}}</aside></div></form>
<script>
(() => {
  const form = document.getElementById('lease'), f = n => form.elements[n];
  const ids = {{ids|tojson}}, editing = {{'true' if old_id else 'false'}};
  let timer, run = 0;
  function layout() {
    const role = form.querySelector('[name=role]:checked').value, lessor = role === 'lessor';
    const finance = lessor && f('classification').value === 'finance', sub = lessor && f('head_lease').value !== '';
    const exempt = !lessor && f('exemption').value !== 'none';
    const shows = {all: true, lessee: !lessor, lessor: lessor, finance: finance, sublet: finance && sub,
                   owned: finance && !sub, rated: finance || (!lessor && !exempt), restore: !lessor && !exempt};
    form.querySelectorAll('label[data-show]').forEach(box => {
      const on = shows[box.dataset.show];
      box.hidden = !on;
      box.querySelectorAll('input,select').forEach(el => el.disabled = !on);
    });
    form.querySelector('[data-label=rate]').textContent = lessor ? 'Implicit rate % a year (0 = solve it)' : 'IBR % a year';
    form.querySelector('[data-label=incentive]').textContent = lessor ? 'Incentives paid to tenant' : 'Incentives received';
    f('rate').required = !lessor && !exempt;
    f('carrying').required = shows.owned;
  }
  async function preview() {
    const mine = ++run;
    try {
      const reply = await fetch(form.dataset.preview, {method: 'POST', body: new FormData(form)});
      if (reply.ok && mine === run) document.getElementById('preview').innerHTML = await reply.text();
    } catch (e) {}
  }
  form.addEventListener('input', () => { layout(); clearTimeout(timer); timer = setTimeout(preview, 350); });
  form.addEventListener('change', e => {
    if (e.target.name === 'role' && !editing && Object.values(ids).includes(f('id').value)) f('id').value = ids[e.target.value];
    layout(); preview();
  });
  document.getElementById('pv-button').hidden = true;
  layout();
})();
</script>""", values=values, form=FORM, options=options, ids=ids, old_id=old["id"] if old else None,
                cancel=url_for("lease_view", lid=old["id"]) if old else url_for("leases"),
                preview=preview_html(values, old, data))


def find(data, lid):
    return next((l for l in data["leases"] if l["id"] == lid), None) or abort(404)


# balance: (title, [(column heading, movement columns)])
SCHEDULES = {
    "liab": ("Lease liability", [("Added or remeasured", ["liab_add", "liab_remeas"]), ("Interest", ["liab_int"]),
                                 ("Payments", ["liab_paid"]), ("Derecognised", ["liab_derec"])]),
    "rou": ("Right-of-use asset", [("Added or remeasured", ["rou_add", "rou_remeas"]), ("Depreciation", ["rou_dep"]),
                                   ("Impairment", ["rou_imp"]), ("Derecognised", ["rou_derec"])]),
    "prov": ("Restoration provision", [("Added or remeasured", ["prov_add", "prov_remeas"]), ("Unwinding", ["prov_int"]),
                                       ("Used or released", ["prov_used"])]),
    "ni": ("Net investment in lease", [("Added or remeasured", ["ni_add", "ni_remeas"]), ("Finance income", ["ni_int"]),
                                       ("Receipts", ["ni_rec"]), ("Derecognised", ["ni_derec"])]),
    "acc_operating": ("Accrued rent", [("Incentives paid", ["acc_inc"]), ("Income recognised", ["acc_pl"]),
                                       ("Billed", ["acc_cash"]), ("Written off", ["acc_wo"])]),
    "idc": ("Deferred direct costs", [("Additions", ["idc_add"]), ("Amortisation", ["idc_amort"]), ("Written off", ["idc_wo"])]),
    "acc_exempt": ("Prepaid or (accrued) rent", [("Incentives", ["acc_inc"]), ("Expense", ["acc_pl"]),
                                                 ("Paid", ["acc_cash"]), ("Written back", ["acc_wo"])]),
}
KIND_SCHEDULES = {"lessee": ["liab", "rou", "prov"], "finance": ["ni"], "operating": ["acc_operating", "idc"],
                  "exempt": ["acc_exempt"]}


def financial_year(d, end_month):
    year = d.year + (d.month > end_month)
    return year, f"FY {year}" if end_month == 12 else f"Year to {calendar.month_abbr[end_month]} {year}"


def schedules(x, end_month, months_of=None):
    """Opening-to-closing tables by financial year; months_of expands that year into months."""
    groups = {}
    for r in x["rows"]:
        year, label = financial_year(r["date"], end_month)
        key = (year, r["date"].strftime("%Y-%m")) if year == months_of else (year, "")
        groups.setdefault(key, [r["date"].strftime("%b %Y") if key[1] else label, []])[1].append(r)
    out = []
    for name in KIND_SCHEDULES[x["kind"]]:
        bal = name.split("_")[0]
        title, cols = SCHEDULES[name]
        lines = [dict(year=year, month=bool(month), label=label, opening=rows[0][bal + "_open"],
                      moves=[sum(r[c] for r in rows for c in keys) for _, keys in cols], closing=rows[-1][bal])
                 for (year, month), (label, rows) in sorted(groups.items())]
        if any(abs(v) > 0.005 for ln in lines for v in [ln["opening"], ln["closing"], *ln["moves"]]):
            out.append(dict(title=title, heads=[h for h, _ in cols], lines=lines))
    return out


def describe(c):
    """A lease change in plain words."""
    num = lambda k: f"{float(c[k]):,.2f}".removesuffix(".00")
    t, parts = c["type"], []
    if t == "review":
        parts.append(f"Rent changed to {num('rent')} a month")
    elif t == "term":
        parts.append(f"Term changed to end on {pdate(c['end']):%d %b %Y}" if c.get("end") else "Terms reassessed")
    elif t == "space":
        parts.append("Space or term reduced by agreement")
        if c.get("pct"):
            parts.append(f"{num('pct')}% given up")
        if c.get("end"):
            parts.append(f"now ends {pdate(c['end']):%d %b %Y}")
    elif t == "end":
        parts.append("Lease terminated")
        if c.get("fee"):
            parts.append(f"fee {num('fee')}")
    elif t == "variable":
        parts.append(f"Variable rent of {num('amount')}")
    elif t == "impairment":
        parts.append(f"Impairment of {num('amount')}")
    if t in ("term", "space") and c.get("rent") not in (None, ""):
        parts.append(f"rent {num('rent')} a month")
    if t in ("term", "space") and c.get("rate") not in (None, ""):
        parts.append(f"discount rate {num('rate')}%")
    return ", ".join(parts)


def lease_cards_terms(l, x, row, ps, pe):
    """The headline figures and the list of terms shown on a lease's overview."""
    period = [r for r in x["rows"] if ps <= r["date"] <= pe]
    add = lambda k: sum(r[k] for r in period)
    if x["kind"] == "lessee":
        cards = [("Lease liability", row["liab"]), ("Right-of-use asset", row["rou"]), ("IBR", f"{row['ibr']*100:.2f}%"),
                 ("Finance cost", row["interest"]), ("Depreciation", row["dep"]), ("Lease payments", row["paid"])]
    elif x["kind"] == "finance":
        cards = [("Net investment", row["ni"]), ("Implicit rate", f"{row['ibr']*100:.2f}%"),
                 ("Finance income", add("ni_int")), ("Receipts", row["received"])]
    elif x["kind"] == "operating":
        cards = [("Rental income", add("acc_pl") + add("var")), ("Receipts", row["received"]),
                 ("Accrued rent", balance_at(x, "acc", pe)), ("Deposit held", l["deposit"])]
    else:
        cards = [("Lease expense", -add("acc_pl")), ("Lease payments", row["paid"])]
    terms = [("Role", role_label(x)), ("Status", row["status"]), ("Property", row["place"] or "-"),
             ("Counterparty", l["counterparty"] or "-"), ("Asset class", l["asset_class"] or "-"),
             ("Start", f"{pdate(l['start']):%d %b %Y}"), ("Original end", f"{pdate(l['end']):%d %b %Y}"),
             ("Current end", f"{x['final']:%d %b %Y}"), ("Original monthly rent", money(l["rent"])),
             ("Paid", f"{CHOICE_TEXT['freq'][l['freq']]}, {CHOICE_TEXT['timing'][l['timing']].lower()}"),
             ("Fixed increase", f"{l['esc']:g}% every 12 months" if l["esc"] else "None"),
             ("Rent-free months", f"{l['free']:g}")]
    if l["review_date"]:
        terms.append(("Next " + l["review_type"], f"{pdate(l['review_date']):%d %b %Y}"))
    for key, label in [("incentive", "Incentives"), ("idc", "Initial direct costs"), ("restoration", "Restoration cost"),
                       ("deposit", "Security deposit"), ("fair_value", "Fair value"), ("carrying", "Carrying amount"),
                       ("residual", "Unguaranteed residual")]:
        if l[key]:
            terms.append((label, money(l[key])))
    if x["kind"] == "exempt":
        terms.append(("Exemption", CHOICE_TEXT["exemption"][l["exemption"]]))
    if l["head_lease"]:
        terms.append(("Sublease of", l["head_lease"] + (f" ({l['share']:g}%)" if l["share"] else "")))
    return cards, terms


@app.route("/lease")
def lease_view():
    data, res, ps, pe = computed()
    lid = request.args.get("lid")
    l = find(data, lid)
    x = next(x for x in res if x["lease"]["id"] == lid)
    tab = request.args.get("tab", "overview")
    row = lease_rows([x], ps, pe, {})[0]
    cards, terms = lease_cards_terms(l, x, row, ps, pe)
    months_of = request.args.get("months", type=int)
    all_dates = request.args.get("all") == "1"
    journals = [j for j in x["journals"] if all_dates or ps <= j["date"] <= pe]
    return page(f"Lease {lid}", """<style>.tabs{display:flex;gap:4px;border-bottom:2px solid #dde3ec;margin-bottom:16px;flex-wrap:wrap}
.tabs a{padding:12px 18px;text-decoration:none;font-weight:600;color:#52607a;margin-bottom:-2px;border-bottom:2px solid transparent}.tabs a.on{color:#1d5a9e;border-color:#1d5a9e}
.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.sch{font-size:12.5px}.sch th,.sch td{padding:7px 5px}.sch tr.m td{color:#52607a;background:#f8fafc}
dl{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:14px;margin:0}dt{font-size:12px;color:#52607a}dd{margin:3px 0 0;font-weight:500}</style>
<div class="row" style="margin-bottom:14px"><a class="btn" href="{{url_for('change', lid=l.id)}}">Change lease</a>
<a class="btn alt" href="{{url_for('lease_form', lid=l.id)}}">Edit original terms</a><a class="btn alt" href="{{url_for('export_lease', lid=l.id)}}">Export this lease</a>
<a class="btn alt" style="color:#a01222;border-color:#a01222" href="{{url_for('delete', lid=l.id)}}">Delete</a></div>
<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px">{% for t,v in cards %}<div class="card kpi" style="margin:0;padding:14px"><span>{{t}}</span><b style="font-size:22px">{{v if v is string else v|money}}</b></div>{% endfor %}</div>
<p class="sub" style="margin:8px 0 14px">Balances and rate at {{pe}}; other figures for {{ps}} to {{pe}}.</p>
<div class="tabs">{% for k,t in [('overview','Overview'),('schedule','Schedule'),('changes','Changes'),('journals','Journals')] %}<a href="{{url_for('lease_view', lid=l.id, tab=k)}}" class="{{'on' if tab==k}}">{{t}}{% if k=='changes' and l.changes %} ({{l.changes|length}}){% endif %}</a>{% endfor %}</div>
{% if tab=='schedule' %}{% for t in tables %}<div class="card"><h2>{{t.title}}</h2><table class="sch"><tr><th>Period</th><th class="n">Opening</th>{% for h in t.heads %}<th class="n">{{h}}</th>{% endfor %}<th class="n">Closing</th></tr>
{% for r in t.lines %}<tr class="{{'m' if r.month}}"><td style="white-space:nowrap">{% if r.month %}{{r.label}}{% else %}<a href="{{url_for('lease_view', lid=l.id, tab='schedule', months=r.year)}}">{{r.label}}</a>{% endif %}</td><td class="n">{{r.opening|money}}</td>{% for v in r.moves %}<td class="n">{{v|money}}</td>{% endfor %}<td class="n">{{r.closing|money}}</td></tr>{% endfor %}</table></div>{% endfor %}
<p class="sub">Select a year to see its months.{% if months_of %} <a href="{{url_for('lease_view', lid=l.id, tab='schedule')}}">Show years only</a>.{% endif %}{% if kind=='lessee' %} Rent paid on or before the start date is part of the right-of-use asset, so it is not in the liability payments.{% endif %}</p>
{% elif tab=='changes' %}<div class="card"><h2>Changes</h2>{% if l.changes %}<table><tr><th>Effective</th><th>What changed</th><th>Reason and remarks</th><th></th></tr>{% for c in l.changes %}<tr><td style="white-space:nowrap">{{c.date}}</td><td>{{describe(c)}}</td><td>{{c.remarks or '-'}}</td>
<td><form method="post" action="{{url_for('undo', lid=l.id, n=loop.index0)}}" data-ask="Remove this change dated {{c.date}}? The figures will be recalculated." onsubmit="return confirm(this.dataset.ask)"><input type="hidden" name="csrf" value="{{csrf}}"><button class="alt">Remove</button></form></td></tr>{% endfor %}</table>{% else %}<p>No changes since the start.</p>{% endif %}</div>
{% elif tab=='journals' %}<div class="card"><h2>Journals {{'for all dates' if all_dates else 'for the period'}}</h2><p><a href="{{url_for('lease_view', lid=l.id, tab='journals', all=0 if all_dates else 1)}}">{{'Show the period only' if all_dates else 'Show all dates'}}</a></p>
<table><tr><th>Date</th><th>Debit</th><th>Credit</th><th class="n">Amount</th><th>Description</th></tr>{% for j in journals %}<tr><td style="white-space:nowrap">{{j.date}}</td><td>{{j.dr}}</td><td>{{j.cr}}</td><td class="n">{{'{:,.2f}'.format(j.amount)}}</td><td>{{j.text}}</td></tr>{% else %}<tr><td colspan="5">No journals in this period.</td></tr>{% endfor %}</table></div>
{% else %}<div class="card"><h2>Terms</h2><dl>{% for t,v in terms %}<div><dt>{{t}}</dt><dd>{{v}}</dd></div>{% endfor %}</dl></div>
<div class="card"><h2>Remarks</h2><p style="white-space:pre-wrap;margin:0">{{l.remarks or 'None.'}}</p></div>{% endif %}""",
                l=l, kind=x["kind"], tab=tab, cards=cards, terms=terms, ps=ps, pe=pe, describe=describe,
                tables=schedules(x, pe.month, months_of) if tab == "schedule" else [], months_of=months_of,
                journals=journals, all_dates=all_dates)


@app.route("/lease/export")
def export_lease():
    data, res, ps, pe = computed()
    lid = request.args.get("lid")
    l = find(data, lid)
    safe = "".join(ch for ch in lid if ch.isalnum() or ch in "-_") or "lease"
    if request.args.get("format") == "pdf":
        one = [x for x in res if x["lease"]["id"] == lid]
        draft = not all(ok for _, ok, _ in pre_checks(res, ps, pe, date.today())[0])
        f = export_pdf(one, data["settings"], data.get("logo"), draft=draft, remarks=True, single=True,
                       sections=["disclosures", "movements", "maturity"])
        log("Export", f"Lease {lid} PDF")
        return send_file(f, as_attachment=True, download_name=f"Lease_{safe}_{pe}.pdf", mimetype="application/pdf")
    wanted = {lid, l["head_lease"]}  # a sublease needs its head lease for the formulas
    f = export_excel([x for x in res if x["lease"]["id"] in wanted], data["settings"], data.get("logo"))
    log("Export", f"Lease {lid} Excel")
    return send_file(f, as_attachment=True, download_name=f"Lease_{safe}_{pe}.xlsx")


CHANGE_TYPES = {"review": "Rent review or CPI", "term": "Extend, or reassess an option",
                "space": "Reduce space or term by agreement", "end": "Terminate", "variable": "Variable rent",
                "impairment": "Impairment"}
KIND_CHANGES = {"lessee": list(CHANGE_TYPES), "exempt": ["review", "term", "space", "end", "variable"],
                "operating": ["review", "term", "space", "end", "variable"], "finance": ["review", "end", "variable"]}
DATED_BY_PERIOD = ("review", "term", "space")  # must start a payment period
CHANGE_HELP = {
    "lessee": {"review": "Index or market rent changes: the liability is remeasured at the original rate and the asset adjusted.",
               "term": "Extension, or an option reassessed: remeasured at a new rate and the asset adjusted.",
               "space": "Scope reduced by agreement: part is derecognised with a gain or loss, then the rest remeasured at a new rate.",
               "end": "Balances are removed, with a gain or loss after any fee.",
               "variable": "Rent not based on an index: expensed, with no change to balances.",
               "impairment": "Reduces the right-of-use asset, with a loss."},
    "finance": {"review": "The net investment is remeasured at the implicit rate, with a gain or loss.",
                "end": "The net investment is removed and the asset taken back; a fee is income.",
                "variable": "Income when earned."},
    "operating": {"review": "The increase is income as it is earned.",
                  "term": "Treated as a new lease: remaining rent is spread over the new term.",
                  "space": "Treated as a new lease: remaining rent is spread from the change date.",
                  "end": "Accrued rent and deferred costs are written off; a fee is income.",
                  "variable": "Income when earned."},
    "exempt": {"review": "The expense is spread again from the change date.", "term": "The expense is spread over the new term.",
               "space": "The expense is spread again from the change date.", "end": "Prepaid or accrued rent is cleared.",
               "variable": "Expensed when incurred."},
}
EFFECT = {"liab": ("Lease liability", ["liab_remeas", "liab_derec"], "liab_int"),
          "rou": ("Right-of-use asset", ["rou_remeas", "rou_derec", "rou_imp"], None),
          "prov": ("Restoration provision", ["prov_remeas", "prov_used"], "prov_int"),
          "ni": ("Net investment", ["ni_remeas", "ni_derec"], "ni_int"),
          "acc": ("Accrued or prepaid rent", ["acc_wo"], None), "idc": ("Deferred direct costs", ["idc_wo"], None)}
CHANGE_JOURNALS = {"Remeasurement", "Excess to P&L", "Derecognition", "Termination fee", "Restoration", "Impairment",
                   "Variable rent", "Write-off", "Write-back", "Asset returned", "Provision settled"}


def change_dates(l):
    """Payment period starts on which a change of terms can take effect."""
    start, end, f = pdate(l["start"]), versions(l)[-1]["end"], int(l["freq"])
    taken = {pdate(c["date"]) for c in l["changes"] if c["type"] in (*DATED_BY_PERIOD, "end")}
    out, k = [], 1
    while (d := add_months(start, k * f)) <= end:
        if d not in taken:
            out.append(d)
        k += 1
    return out


def current_terms(x, today):
    l, v = x["lease"], x["versions"][-1]
    start = pdate(l["start"])
    at = max(start, min(today, x["final"]))
    for v in x["versions"]:
        if v["frm"] <= at < v["until"]:
            break
    rent = v["base"] * (1 + l["esc"] / 100) ** (max(month_index(start, at) - v["anchor"], 0) // 12)
    last = x["rows"][-1]
    rate = last["rate"] if last["new_rate"] is None else last["new_rate"]
    out = [("Monthly rent now", money(rent)), ("Current end date", f"{x['final']:%d %b %Y}"),
           ("Paid", f"{CHOICE_TEXT['freq'][l['freq']]}, {CHOICE_TEXT['timing'][l['timing']].lower()}")]
    if x["kind"] in ("lessee", "finance"):
        out.append(("IBR" if x["kind"] == "lessee" else "Implicit rate", f"{rate*100:.2f}%"))
    return out


def change_effect(before, after, c, end_month):
    """What the change itself does, found by comparing the lease with and without it."""
    d = pdate(c["date"])
    old = next((r for r in before["rows"] if r["date"] == d), None)
    new = next(r for r in after["rows"] if r["date"] == d)
    get = lambda r, k: r[k] if r else 0.0
    balances = []
    for key, (name, moves, accrual) in EFFECT.items():
        diff = sum(new[m] - get(old, m) for m in moves)
        start = new[key + "_open"] + (new[accrual] if accrual else 0)
        if abs(diff) > 0.005:
            balances.append((name, start, diff, start + diff))
    seen = [(j["dr"], j["cr"], round(j["amount"], 2)) for j in before["journals"] if j["date"] == d]
    journals = []
    for j in after["journals"]:
        if j["date"] == d and j["text"] in CHANGE_JOURNALS:
            key = (j["dr"], j["cr"], round(j["amount"], 2))
            if key in seen:
                seen.remove(key)
            else:
                journals.append(j)
    kind = after["kind"]
    measures = {"lessee": [("Finance cost", ["liab_int"], 1), ("Depreciation", ["rou_dep"], -1)],
                "finance": [("Finance income", ["ni_int"], 1)], "operating": [("Rental income", ["acc_pl", "var"], 1)],
                "exempt": [("Lease expense", ["acc_pl"], -1)]}[kind]
    measures = measures + [("Receipts" if after["lease"]["role"] == "lessor" else "Lease payments", ["cash"], 1)]

    def yearly(x):
        out = {}
        for r in x["rows"]:
            y = out.setdefault(financial_year(r["date"], end_month), [0.0] * len(measures))
            for i, (_, cols, sign) in enumerate(measures):
                y[i] += sign * sum(r[k] for k in cols)
        return out

    a, b = yearly(before), yearly(after)
    zero = [0.0] * len(measures)
    years = [(label, [n - o for n, o in zip(b.get((y, label), zero), a.get((y, label), zero))])
             for y, label in sorted(set(a) | set(b))]
    return dict(balances=balances, gain=new["gain"] - get(old, "gain"), journals=journals,
                heads=[m[0] for m in measures], years=[y for y in years if any(abs(v) > 0.5 for v in y[1])])


def read_change(l, f):
    """Turn the form into a change record, or raise ValueError."""
    kind = f["type"]
    if kind not in KIND_CHANGES[kind_of(l)]:
        raise ValueError("That type of change does not apply to this lease")
    if not f["date"]:
        raise ValueError("Choose the effective date")
    c = {"type": kind, "date": pdate(f["date"]).isoformat()}
    rated = kind_of(l) == "lessee" and kind in ("term", "space")
    need = {"review": ["rent"], "variable": ["amount"], "impairment": ["amount"]}.get(kind, [])
    if rated:
        need = need + ["rate"]
    if kind == "term" and not f["end"]:
        need.append("end")
    if kind == "space" and not (f["pct"] or f["end"]):
        need.append("pct")
    names = {"rent": "new monthly rent", "rate": "new IBR", "end": "new end date", "pct": "space given up", "amount": "amount"}
    if missing := [names[k] for k in need if not f[k]]:
        raise ValueError("This change also needs: " + ", ".join(missing))
    used = {"review": ["rent"], "term": ["rent"], "space": ["rent", "pct"], "end": ["fee"], "variable": ["amount"],
            "impairment": ["amount"]}[kind] + (["rate"] if rated else [])
    for k in used:
        if f[k]:
            try:
                c[k] = float(f[k].replace(",", ""))
            except ValueError:
                raise ValueError(f"Enter a number for {names.get(k, k)}")
            if not 0 <= c[k] < 1e12 or (k in ("rate", "pct") and c[k] >= 100):
                raise ValueError(f"Check the value of {names.get(k, k)}")
    if f["end"] and kind in ("term", "space"):
        c["end"] = pdate(f["end"]).isoformat()
    c["remarks"] = f["remarks"][:1000]
    if not pdate(l["start"]) < pdate(c["date"]) <= versions(l)[-1]["end"]:
        raise ValueError("The date must fall inside the lease term, after the start date")
    return c


@app.route("/lease/change", methods=["GET", "POST"])
def change():
    data, res, ps, pe = computed()
    lid = request.args.get("lid")
    l = find(data, lid)
    x = next(x for x in res if x["lease"]["id"] == lid)
    kind, types = x["kind"], KIND_CHANGES[x["kind"]]
    f = {k: request.form.get(k, "") for k in ("type", "date", "end", "rent", "rate", "pct", "fee", "amount", "remarks")}
    f["type"] = f["type"] if f["type"] in types else types[0]
    effect, token = None, ""
    if request.method == "POST":
        try:
            c = read_change(l, f)
            new = copy.deepcopy(data)
            find(new, lid)["changes"].append(c)
            after = next(y for y in run_all(new["leases"]) if y["lease"]["id"] == lid)
            # ties Apply to exactly what was previewed, against the register as it was then
            token = hashlib.sha256(json.dumps([lid, c, data["leases"]], sort_keys=True).encode()).hexdigest()
            if request.form.get("action") == "apply":
                if request.form.get("seen") == token:
                    save(new)
                    log("Change", f"{lid}: {CHANGE_TYPES[c['type']]} effective {c['date']} applied")
                    flash("Change applied.")
                    return redirect(url_for("lease_view", lid=lid, tab="changes"))
                flash("The details changed since your preview. Check the new preview, then apply.")
            effect = change_effect(x, after, c, pe.month)
        except (ValueError, OverflowError, StopIteration) as e:
            flash(str(e) or "This change cannot be applied.")
    return page(f"Change lease {lid}", """<style>[hidden]{display:none!important}.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}</style>
<form method="post" id="chg"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="seen" value="{{token}}">
<div style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start"><div style="flex:999 1 480px;min-width:0">
<div class="card"><h2>1. What changed?</h2><div class="grid"><label>Type<select name="type">{% for v in types %}<option value="{{v}}" {{'selected' if f.type==v}}>{{names[v]}}</option>{% endfor %}</select></label>
{% set periodic = f.type in by_period %}
<label data-when="period" {{'hidden' if not periodic}}>Effective date<select name="date" {{'disabled' if not periodic}}><option value="">Choose a period start</option>{% for d in dates %}<option value="{{d}}" {{'selected' if f.date==d.isoformat()}}>{{d.strftime('%d %b %Y')}}</option>{% endfor %}</select></label>
<label data-when="any" {{'hidden' if periodic}}>Effective date<input type="date" name="date" value="{{f.date}}" min="{{first}}" max="{{last}}" {{'disabled' if periodic}}></label>
{% for key,text,when in fields %}<label data-for="{{when}}" {{'hidden' if f.type not in when.split()}}>{{text}}<input {{'type=date' if key=='end' else 'inputmode=decimal'}} name="{{key}}" value="{{f[key]}}" {{'disabled' if f.type not in when.split()}}></label>{% endfor %}</div>
<p id="help" style="color:#52607a">{{help[f.type]}}</p>
<label>Reason and remarks<textarea name="remarks" rows="2" maxlength="1000">{{f.remarks}}</textarea></label></div></div>
<aside class="card" style="flex:1 1 230px;background:#eaf1fa;border-color:#c9d9ee"><h2>The lease now</h2>{% for t,v in now %}<div style="padding:7px 0;border-bottom:1px solid #c9d9ee"><span style="color:#52607a;font-size:12px">{{t}}</span><br><b>{{v}}</b></div>{% endfor %}</aside></div>
{% if effect %}<div id="effect"><div class="card"><h2>2. Effect of the change</h2>{% if effect.balances %}<table class="num"><tr><th>Balance</th><th>Before</th><th>Effect of change</th><th>After</th></tr>{% for n,a,d,b in effect.balances %}<tr><td>{{n}}</td><td>{{a|money}}</td><td>{{d|money}}</td><td>{{b|money}}</td></tr>{% endfor %}</table>
{% else %}<p>No balance changes on the effective date. See the effect by year below.</p>{% endif %}<p><b>Gain or (loss):</b> {{effect.gain|money}}</p>
{% if effect.journals %}<h2>Journals caused by the change</h2><table><tr><th>Debit</th><th>Credit</th><th class="n">Amount</th></tr>{% for j in effect.journals %}<tr><td>{{j.dr}}</td><td>{{j.cr}}</td><td class="n">{{'{:,.2f}'.format(j.amount)}}</td></tr>{% endfor %}</table>{% endif %}</div>
<div class="card"><h2>3. Increase or (decrease) by year</h2>{% if effect.years %}<table class="num"><tr><th>Year</th>{% for h in effect.heads %}<th>{{h}}</th>{% endfor %}</tr>{% for label,vals in effect.years %}<tr><td>{{label}}</td>{% for v in vals %}<td>{{v|money}}</td>{% endfor %}</tr>{% endfor %}</table>{% else %}<p>No change to yearly figures.</p>{% endif %}</div></div>
<p id="stale" class="msg" hidden>You edited the details. Preview again before applying.</p>{% endif %}
<div class="row"><button name="action" value="preview" class="alt">Preview effect</button>{% if effect %}<button name="action" value="apply" id="apply">Apply change</button>{% endif %}<a class="btn alt" href="{{url_for('lease_view', lid=lid)}}">Cancel</a></div></form>
<script>
(() => {
  const form = document.getElementById('chg'), help = {{help|tojson}}, byPeriod = {{by_period|list|tojson}};
  const set = (box, on) => { box.hidden = !on; box.querySelector('input,select').disabled = !on; };
  form.elements['type'].addEventListener('change', e => {
    const kind = e.target.value, periodic = byPeriod.includes(kind);
    set(form.querySelector('[data-when=period]'), periodic);
    set(form.querySelector('[data-when=any]'), !periodic);
    form.querySelectorAll('[data-for]').forEach(box => set(box, box.dataset.for.split(' ').includes(kind)));
    document.getElementById('help').textContent = help[kind];
  });
  const stale = () => {
    const apply = document.getElementById('apply');
    if (!apply || apply.hidden) return;
    apply.hidden = true;
    document.getElementById('effect').style.opacity = .4;
    document.getElementById('stale').hidden = false;
  };
  form.addEventListener('input', stale);
  form.addEventListener('change', stale);
})();
</script>""", f=f, types=types, names=CHANGE_TYPES, by_period=DATED_BY_PERIOD, dates=change_dates(l), lid=lid, token=token,
                first=pdate(l["start"]) + ONE, last=x["final"], help=CHANGE_HELP[kind], now=current_terms(x, date.today()),
                effect=effect, fields=[
                    ("end", "New end date", "term space"), ("rent", "New monthly rent", "review term space"),
                    *([("rate", "New IBR % a year", "term space")] if kind == "lessee" else []),
                    ("pct", "Space given up %", "space"), ("fee", "Termination fee", "end"),
                    ("amount", "Amount", "variable impairment")])


@app.post("/lease/undo/<int:n>")
def undo(n):
    data = load()
    l = find(data, request.args.get("lid"))
    if 0 <= n < len(l["changes"]):
        l["changes"].pop(n)
        try:
            run_all(data["leases"])
            save(data)
            log("Change removed", f"{l['id']}: change {n + 1} removed")
            flash("Change removed.")
        except (ValueError, StopIteration) as e:
            flash(f"Cannot remove: {e}")
    return redirect(url_for("lease_view", lid=l["id"], tab="changes"))


def with_subleases(data, lid):
    """The lease and every sublease below it, head lease first."""
    out, queue = [], [lid]
    while queue:
        cur = queue.pop(0)
        if cur not in out:
            out.append(cur)
            queue += [o["id"] for o in data["leases"] if o["head_lease"] == cur]
    return out


@app.route("/lease/delete", methods=["GET", "POST"])
def delete():
    data = load()
    l = find(data, request.args.get("lid"))
    ids = with_subleases(data, l["id"])
    if request.method == "POST":
        if len(ids) > 1 and request.form.get("confirm", "").strip().upper() != l["id"].upper():
            flash(f"Type {l['id']} to confirm deleting {len(ids)} leases.")
        else:
            backup = make_backup(f"Before deleting {', '.join(ids)}")
            data["leases"] = [o for o in data["leases"] if o["id"] not in ids]
            retire_contracts(data, ids)
            save(data)
            log("Delete", f"{', '.join(ids)} deleted")
            flash(f"Deleted {', '.join(ids)}. A backup was saved first (see Backup and log).")
            return redirect(url_for("leases"))
    byid = {x["lease"]["id"]: x for x in run_all(data["leases"])}
    rows = [(i, find(data, i), len(byid[i]["journals"])) for i in ids]
    return page(f"Delete lease {l['id']}", """<div class="card" style="max-width:640px"><h2>Delete {{rows|length}} lease{{'s' if rows|length>1}}?</h2>
<p>{% if rows|length>1 %}This also deletes the {{'sublease' if rows|length==2 else 'subleases'}} below. {% endif %}It cannot be undone from the app. A backup copy of your data is saved first.</p>
<table><tr><th>Lease</th><th>Property</th><th class="n" style="text-align:right">Journals removed</th></tr>
{% for i,o,n in rows %}<tr><td>{{i}} ({{'head lease' if loop.first and rows|length>1 else ('sublease of '+o.head_lease if o.head_lease else 'lease')}})</td><td>{{o.property}} {{o.unit}}</td><td style="text-align:right">{{n}}</td></tr>{% endfor %}</table>
<form method="post" style="margin-top:14px"><input type="hidden" name="csrf" value="{{csrf}}">
{% if rows|length>1 %}<label>Type the lease ID ({{lid}}) to confirm<input name="confirm" autocomplete="off" required></label>{% endif %}
<div class="row" style="margin-top:14px;justify-content:flex-end"><a class="btn alt" href="{{url_for('lease_view', lid=lid)}}">Cancel</a><button style="background:#a01222;border-color:#a01222">Delete {{rows|length}} lease{{'s' if rows|length>1}}</button></div></form></div>""", rows=rows, lid=l["id"])


@app.route("/disclosures")
def disclosures():
    data, res, ps, pe = computed()
    rep = report(res, ps, pe)
    tab = request.args.get("tab")
    tab = tab if tab in ("movements", "maturity") else "summary"
    cur, prv = f"{rep['pe']:%d %b %Y}", f"{rep['ppe']:%d %b %Y}"
    tables = []
    for now, before in zip(rep["movements"], rep["movements_prior"]):
        if now[4] or before[4]:
            periods = [(label, lines, [sum(c) for c in zip(*(l[1:] for l in lines))] or [0] * (len(now[3]) + 2))
                       for label, lines in ((f"To {cur}", now[4]), (f"To {prv}", before[4]))]
            tables.append((now[0], now[3], periods))
    names = {x["lease"]["id"]: f"{x['lease']['property']} {x['lease']['unit']}".strip() for x in res}
    return page("Disclosures and movements", """<style>.tabs{display:flex;gap:4px;border-bottom:2px solid #dde3ec;margin-bottom:16px;flex-wrap:wrap}
.tabs a{padding:12px 18px;text-decoration:none;font-weight:600;color:#52607a;margin-bottom:-2px;border-bottom:2px solid transparent}.tabs a.on{color:#1d5a9e;border-color:#1d5a9e}
.num td{font-variant-numeric:tabular-nums}.num tr.total td{font-weight:600}.num tr.sum td{font-weight:600;border-top:2px solid #b7c1d3}
.open{min-height:0;padding:4px 0;border:0;background:none;color:#1d5a9e;font:600 14px inherit;white-space:nowrap}
tbody.detail td{background:#f8fafc;font-size:13px}tbody.detail td:first-child{padding-left:22px}tbody.detail small{display:block;color:#52607a}</style>
<div class="row" style="justify-content:flex-end;margin-bottom:14px"><a class="btn alt" href="{{url_for('settings')}}">Change period</a>
<a class="btn alt" href="{{url_for('download', kind='xlsx')}}">Excel</a><a class="btn alt" href="{{url_for('download', kind='pdf')}}">PDF</a></div>
<div class="tabs">{% for k,n in [('summary','Summary'),('movements','Movements'),('maturity','Maturity')] %}<a class="{{'on' if tab==k}}" href="{{url_for('disclosures', tab=k)}}">{{n}}</a>{% endfor %}</div>
{% if tab=='summary' %}
<div class="card"><h2>Amounts recognised</h2><table class="num"><tr><th></th><th>Period to {{cur}}</th><th>Period to {{prv}}</th></tr>
{% for s,l,a,b in rep.lines %}{% if loop.changed(s) %}<tr><th>{{s}}</th><th></th><th></th></tr>{% endif %}<tr><td>{{l}}</td><td>{{a|money}}</td><td>{{b|money}}</td></tr>{% endfor %}</table></div>
<div class="card"><h2>Balances at period end</h2><table class="num"><tr><th></th><th>{{cur}}</th><th>{{prv}}</th></tr>
{% for k,n in rows %}<tr><td {% if n.startswith('of which') %}style="padding-left:24px"{% endif %}>{{n}}</td><td>{{rep.heads[k]|money}}</td><td>{{rep.prior[k]|money}}</td></tr>{% endfor %}
<tr><td>Weighted average IBR on lease liabilities</td><td>{{'%.2f'|format(rep.heads.wa_rate*100)}}%</td><td>{{'%.2f'|format(rep.prior.wa_rate*100)}}%</td></tr></table></div>
{% if rep.by_class %}<div class="card"><h2>Right-of-use assets by class</h2><table class="num"><tr><th>Class</th><th>Carrying amount {{cur}}</th><th>Carrying amount {{prv}}</th><th>Depreciation, period to {{cur}}</th><th>Depreciation, period to {{prv}}</th></tr>
{% for c,a,d,b,e in rep.by_class %}<tr><td>{{c}}</td><td>{{a|money}}</td><td>{{b|money}}</td><td>{{d|money}}</td><td>{{e|money}}</td></tr>{% endfor %}
<tr class="sum"><td>Total</td>{% for i in [1,3,2,4] %}<td>{{rep.by_class|sum(attribute=i|string)|money}}</td>{% endfor %}</tr></table></div>{% endif %}
{% elif tab=='movements' %}
{% for title,heads,periods in tables %}<div class="card"><h2>{{title}}</h2><table class="num"><thead><tr><th>Period</th><th>Opening</th>{% for h in heads %}<th>{{h}}</th>{% endfor %}<th>Closing</th></tr></thead>
{% for label,lines,totals in periods %}<tbody><tr class="total"><td>{% if lines %}<button type="button" class="open" aria-expanded="false">&#9656; {{label}}</button>{% else %}{{label}}{% endif %}</td>{% for v in totals %}<td>{{v|money}}</td>{% endfor %}</tr></tbody>
<tbody class="detail" hidden>{% for line in lines %}<tr><td><a href="{{url_for('lease_view', lid=line[0])}}">{{line[0]}}</a><small>{{names[line[0]]}}</small></td>{% for v in line[1:] %}<td>{{v|money}}</td>{% endfor %}</tr>{% endfor %}</tbody>{% endfor %}</table></div>
{% else %}<div class="card"><p>No movements in either period.</p></div>{% endfor %}
<script>document.querySelectorAll('.open').forEach(b => b.addEventListener('click', () => {
  const body = b.closest('tbody').nextElementSibling;
  body.hidden = !body.hidden;
  b.setAttribute('aria-expanded', !body.hidden);
  b.textContent = (body.hidden ? '▸ ' : '▾ ') + b.textContent.slice(2);
}));</script>
{% else %}
<div class="card"><h2>Maturity analysis (undiscounted)</h2><table class="num"><tr><th></th>{% for n in buckets %}<th>{{n}}</th>{% endfor %}<th>Total</th></tr>
{% for k,n in mat %}<tr><th colspan="8">{{n}}</th></tr>{% for label,due in [('At '+cur, rep.maturity), ('At '+prv, rep.maturity_prior)] %}<tr><td style="white-space:nowrap">{{label}}</td>{% for v in due[k] %}<td>{{v|money}}</td>{% endfor %}<td>{{due[k]|sum|money}}</td></tr>{% endfor %}{% endfor %}</table></div>
{% for title,recon in [('Lessee: payments to lease liabilities', lessee), ('Lessor: finance lease receipts to net investment', finance)] %}
<div class="card"><h2>{{title}}</h2><table class="num"><tr><th></th><th>{{cur}}</th><th>{{prv}}</th></tr>
{% for n,k,sign in recon %}<tr class="{{'sum' if loop.last}}"><td>{{n}}</td><td>{{(rep.heads[k]*sign)|money}}</td><td>{{(rep.prior[k]*sign)|money}}</td></tr>{% endfor %}</table></div>{% endfor %}
{% endif %}""", rep=rep, tab=tab, cur=cur, prv=prv, tables=tables, names=names, rows=BALANCE_ROWS, buckets=BUCKETS,
                mat=MATURITY, lessee=LESSEE_RECON, finance=FINANCE_RECON)


def preset_period(name, today):
    if name == "last":
        return date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)
    if name == "quarter":
        a = date(today.year, (today.month - 1) // 3 * 3 + 1, 1)
        return a, add_months(a, 3) - ONE
    return date(today.year, 1, 1), date(today.year, 12, 31)


@app.route("/reports", methods=["GET", "POST"])
def reports():
    if request.method == "POST":
        data = load()
        preset = request.form.get("preset")
        try:
            if preset in ("this", "last", "quarter"):
                a, b = preset_period(preset, date.today())
            else:
                a, b = pdate(request.form.get("period_start", "")), pdate(request.form.get("period_end", ""))
            check_period(a, b)
            data["settings"].update(period_start=a.isoformat(), period_end=b.isoformat())
            save(data)
            log("Settings", f"Period set to {a} to {b}")
            flash(f"Period set to {a:%d %b %Y} to {b:%d %b %Y}. All screens now use it.")
            return redirect(url_for("reports"))
        except ValueError as e:
            flash(str(e) if "period" in str(e) else "Enter both dates of the period.")
    data, res, ps, pe = computed()
    checks, warnings = pre_checks(res, ps, pe, date.today())
    return page("Reports and export", """<style>.chk{display:inline-block;margin:0 18px 8px 0;font-weight:400}.chk input,.radio input{width:auto;min-height:0;margin:0 6px 0 0}
.pass{color:#1e6b3a;font-weight:600}.fail{color:#a01222;font-weight:600}fieldset{border:0;padding:0;margin:0 0 14px}legend{font-size:13px;font-weight:600;padding:0;margin-bottom:8px}</style>
<div class="card"><h2>Reporting period</h2><form method="post"><input type="hidden" name="csrf" value="{{csrf}}">
<div class="row" style="margin-bottom:12px"><button class="alt" name="preset" value="this">This year</button><button class="alt" name="preset" value="last">Last year</button><button class="alt" name="preset" value="quarter">This quarter</button></div>
<div class="row" style="align-items:flex-end"><label>From<input type="date" name="period_start" value="{{st.period_start}}"></label><label>To<input type="date" name="period_end" value="{{st.period_end}}"></label><button class="alt">Apply dates</button></div></form></div>
<div class="card"><h2>Checks before export</h2><table><tr><th>Check</th><th>Result</th></tr>
{% for label,ok,detail in checks %}<tr><td>{{label}}</td><td>{% if ok %}<span class="pass">&#10003; Pass</span>{% else %}<span class="fail">&#10007; Fail</span> {{detail}}{% endif %}</td></tr>{% endfor %}</table>
{% if failed %}<p class="msg" style="margin:12px 0 0">A check failed. You can still export, but the PDF is marked Draft.</p>{% endif %}
{% if warnings %}<p class="msg" style="margin:12px 0 0">{% for w in warnings %}{{w}}<br>{% endfor %}</p>{% endif %}</div>
<div class="card"><h2>PDF report</h2><form method="post" action="{{url_for('report_pdf')}}"><input type="hidden" name="csrf" value="{{csrf}}">
<fieldset><legend>Sections</legend>{% for k,n in sections %}<label class="chk"><input type="checkbox" name="section" value="{{k}}" checked>{{n}}</label>{% endfor %}<label class="chk"><input type="checkbox" name="remarks" value="1">Remarks appendix</label></fieldset>
<div class="grid"><label>Prepared by<input name="prepared" maxlength="80" value="{{who.prepared}}"></label><label>Reviewed by<input name="reviewed" maxlength="80" value="{{who.reviewed}}"></label><label>Sign-off date<input type="date" name="date" value="{{today}}"></label></div>
<fieldset style="margin-top:14px"><legend>Status</legend><label class="chk radio"><input type="radio" name="status" value="draft" {{'checked'}}>Draft</label><label class="chk radio"><input type="radio" name="status" value="final" {{'disabled' if failed}}>Final</label></fieldset>
<button>Download PDF</button></form></div>
<div class="card"><h2>Editable Excel workbook</h2><p>Disclosures, register, movements, schedules with live formulas, cash flows and journals.</p><a class="btn" href="{{url_for('download', kind='xlsx')}}">Download Excel</a></div>
<div class="card"><h2>Journals for your accounting system</h2><p>CSV file for the period. Account codes are optional: <a href="{{url_for('settings')}}#accounts">set them in Settings</a>.</p>
<div class="row"><a class="btn alt" href="{{url_for('journal_file', by='lease')}}">By lease</a><a class="btn alt" href="{{url_for('journal_file', by='account')}}">Totalled by account</a></div></div>
<div class="card"><h2>Single-lease report</h2>{% if leases %}<form method="get" action="{{url_for('export_lease')}}"><label style="max-width:480px">Lease<select name="lid">{% for i,n in leases %}<option value="{{i}}">{{i}} {{n}}</option>{% endfor %}</select></label>
<p class="row"><button class="alt" name="format" value="xlsx">Excel</button><button class="alt" name="format" value="pdf">PDF</button></p></form>{% else %}<p>No leases yet.</p>{% endif %}</div>""",
                checks=checks, warnings=warnings, failed=not all(ok for _, ok, _ in checks), sections=PDF_SECTIONS,
                who={"prepared": "", "reviewed": "", **data.get("signoff", {})}, today=date.today().isoformat(),
                leases=[(x["lease"]["id"], f"{x['lease']['property']} {x['lease']['unit']}") for x in res])


@app.post("/reports/pdf")
def report_pdf():
    data, res, ps, pe = computed()
    sections = request.form.getlist("section")
    if not sections:
        flash("Tick at least one section for the PDF.")
        return redirect(url_for("reports"))
    who = {k: request.form.get(k, "").strip()[:80] for k in ("prepared", "reviewed")}
    try:
        signed = f"{pdate(request.form.get('date', '')):%d %b %Y}"
    except ValueError:
        signed = ""
    data["signoff"] = who
    save(data)
    failed = not all(ok for _, ok, _ in pre_checks(res, ps, pe, date.today())[0])
    draft = failed or request.form.get("status") != "final"
    f = export_pdf(res, data["settings"], data.get("logo"), sections, bool(request.form.get("remarks")),
                   {**who, "date": signed}, draft)
    log("Export", f"PDF report{' (Draft)' if draft else ''} for {ps} to {pe}")
    return send_file(f, as_attachment=True, download_name=f"IFRS16_{pe}{'_draft' if draft else ''}.pdf", mimetype="application/pdf")


@app.route("/download/journals")
def journal_file():
    data, res, ps, pe = computed()
    by = "account" if request.args.get("by") == "account" else "lease"
    f = journals_csv(res, ps, pe, data.get("accounts", {}), by)
    log("Export", f"Journal file by {by} for {ps} to {pe}")
    return send_file(f, as_attachment=True, download_name=f"Journals_by_{by}_{pe}.csv", mimetype="text/csv")


@app.route("/download/<kind>")
def download(kind):
    data, res, ps, pe = computed()
    if kind not in ("xlsx", "pdf"):
        abort(404)
    if kind == "xlsx":
        f = export_excel(res, data["settings"], data.get("logo"))
    else:
        draft = not all(ok for _, ok, _ in pre_checks(res, ps, pe, date.today())[0])
        f = export_pdf(res, data["settings"], data.get("logo"), draft=draft)
    log("Export", f"{'Excel workbook' if kind == 'xlsx' else 'PDF report'} for {ps} to {pe}")
    return send_file(f, as_attachment=True, download_name=f"IFRS16_{pe}.{kind}")


@app.route("/template")
def template():
    if request.args.get("format") == "csv":
        return send_file(template_csv(), as_attachment=True, download_name="lease_import_template.csv", mimetype="text/csv")
    return send_file(template_xlsx(), as_attachment=True, download_name="lease_import_template.xlsx")


PENDING = {}


def lease_hash(data):
    return hashlib.sha256(json.dumps(data["leases"], sort_keys=True).encode()).hexdigest()


def show_import(raw, filename, mode, valid_only):
    data = load()
    result = import_preview(raw, filename, data, mode, valid_only)
    now = datetime.now()
    for k in [k for k, v in PENDING.items() if (now - v["time"]).total_seconds() > 1800]:
        del PENDING[k]
    while len(PENDING) >= 5:
        del PENDING[min(PENDING, key=lambda k: PENDING[k]["time"])]
    token = secrets.token_hex(16)
    PENDING[token] = dict(time=now, raw=raw, filename=filename, mode=mode, valid_only=valid_only, new=result["new"],
                          counts=result["counts"], base=lease_hash(data))
    log("Import", f"{filename} checked: {result['counts']['new']} new, {result['counts']['update']} updates, {result['counts']['errors']} errors")
    return page("Check the import", """<style>.pill{display:inline-block;padding:2px 9px;border-radius:99px;font-size:12px;font-weight:600}
.New{background:#dff3e6;color:#1e6b3a}.Update{background:#fdf0d5;color:#6b4200}.Skipped{background:#e6eaf1;color:#52607a}.Error{background:#fbe0e3;color:#a01222}.Add{background:#dff3e6;color:#1e6b3a}
.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}td ul{margin:0;padding-left:16px}</style>
<div class="card"><h2>{{filename}}</h2><p><b>{{c.total}} rows:</b> {{c['new']}} new, {{c['update']}} to update, {{c.skipped}} skipped, {{c.errors}} with errors{% if c.changes %}; {{c.changes}} changes to add{% endif %}.</p>
{% for n in notices %}<p class="msg">{{n}}</p>{% endfor %}
{% if c['update'] %}<p class="msg">{{c['update']}} existing lease{{'s' if c['update']>1}} will be overwritten with the values in this file. Their change history is kept. See the differences below.</p>{% endif %}
{% if c.errors and not valid_only %}<p class="msg" style="background:#fbe0e3;color:#a01222"><b>Nothing will be imported until every error is fixed.</b> Fix the file and check it again, or import only the valid rows.</p>
{% elif c.errors %}<p class="msg">Rows with errors are left out. Only the valid rows will be imported.</p>{% endif %}
<div class="row"><form method="post" action="{{url_for('import_confirm')}}"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="token" value="{{token}}">
{% if can %}<button>Import {{c['new'] + c['update']}} lease{{'s' if c['new'] + c['update'] != 1}}{% if c.changes %} and {{c.changes}} change{{'s' if c.changes>1}}{% endif %}</button>{% endif %}</form>
{% if c.errors and not valid_only and c['new'] + c['update'] %}<form method="post" action="{{url_for('import_valid')}}"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="token" value="{{token}}"><button class="alt">Check importing only the valid rows</button></form>{% endif %}
<a class="btn alt" href="{{url_for('importer')}}">Cancel</a></div></div>
<div class="card"><h2>Leases</h2><table><tr><th>Row</th><th>Lease</th><th>Result</th><th>Details</th><th class="n">Lease liability</th><th class="n">Right-of-use asset</th><th class="n">Net investment</th></tr>
{% for r in rows %}<tr><td>{{r.n}}</td><td>{{r.id or '(blank)'}}</td><td><span class="pill {{r.action}}">{{r.action}}</span></td><td>{% if r.detail %}<ul>{% for d in r.detail %}<li>{{d}}</li>{% endfor %}</ul>{% endif %}</td>
<td class="n">{{r.liab|money}}</td><td class="n">{{r.rou|money}}</td><td class="n">{{r.ni|money}}</td></tr>{% endfor %}</table>
<p style="color:#52607a">Balances are at {{st.period_end}}, calculated as the app would after the import.</p></div>
{% if changes %}<div class="card"><h2>Changes</h2><table><tr><th>Row</th><th>Lease</th><th>Result</th><th>Details</th></tr>
{% for ch in changes %}<tr><td>{{ch.n}}</td><td>{{ch.lease or '(blank)'}}</td><td><span class="pill {{ch.status}}">{{ch.status}}</span></td><td>{{ch.text}}</td></tr>{% endfor %}</table></div>{% endif %}""",
                filename=filename, c=result["counts"], rows=result["rows"], changes=result["changes"], notices=result["notices"],
                token=token, can=result["new"] is not None, valid_only=valid_only)


@app.route("/import", methods=["GET", "POST"])
def importer():
    if request.method == "POST":
        upload = request.files.get("file")
        if not upload or not upload.filename:
            flash("Choose a file to check.")
        else:
            try:
                raw = upload.read(IMPORT_BYTES + 1)
                return show_import(raw, upload.filename, "add" if request.form.get("mode") == "add" else "update",
                                   bool(request.form.get("valid_only")))
            except ValueError as e:
                flash(f"Nothing was imported. {e}")
            except Exception:
                flash("Nothing was imported. The file could not be read.")
    return page("Import data", """<div class="card"><h2>1. Get the template</h2><p>Fill in the Leases sheet. The Help sheet lists every column. Add a Changes sheet row for each change you want to load with the lease.</p>
<div class="row"><a class="btn alt" href="{{url_for('template')}}">Excel template</a><a class="btn alt" href="{{url_for('template', format='csv')}}">CSV template</a></div></div>
<form method="post" enctype="multipart/form-data" class="card"><input type="hidden" name="csrf" value="{{csrf}}"><h2>2. Check your file</h2>
<label>Excel (.xlsx) or CSV file, up to 5 MB and 2,000 leases<input type="file" name="file" accept=".xlsx,.csv" required></label>
<fieldset style="border:0;padding:0;margin:14px 0 0"><label style="font-weight:400"><input type="radio" name="mode" value="update" checked style="width:auto;min-height:0;margin:0 6px 0 0">Add new leases and update existing ones (a lease with the same ID is overwritten, its change history is kept)</label>
<label style="font-weight:400;margin-top:6px"><input type="radio" name="mode" value="add" style="width:auto;min-height:0;margin:0 6px 0 0">Add new leases only (leases already in the app are left untouched)</label></fieldset>
<label style="font-weight:400;margin-top:12px"><input type="checkbox" name="valid_only" value="1" style="width:auto;min-height:0;margin:0 6px 0 0">If some rows have errors, import only the valid rows</label>
<p style="color:#52607a">Nothing is saved yet. You will see exactly what the import would do, and a backup is saved before anything changes.</p><p><button>Check the file</button></p></form>""")


@app.post("/import/valid")
def import_valid():
    p = PENDING.get(request.form.get("token", ""))
    if not p:
        flash("The check expired. Choose the file again.")
        return redirect(url_for("importer"))
    return show_import(p["raw"], p["filename"], p["mode"], True)


@app.post("/import/confirm")
def import_confirm():
    p = PENDING.pop(request.form.get("token", ""), None)
    data = load()
    if not p or p["new"] is None:
        flash("The check expired or there is nothing to import. Choose the file again.")
    elif p["base"] != lease_hash(data):
        flash("Your leases changed since the check. Choose the file again so the import is checked against the latest data.")
    else:
        make_backup("Before import")
        save(p["new"])
        c = p["counts"]
        log("Import", f"{p['filename']}: {c['new']} added, {c['update']} updated, {c['changes']} changes")
        extra = f" with {c['changes']} changes" if c["changes"] else ""
        flash(f"Imported {c['new']} new and {c['update']} updated leases{extra}. A backup was saved first.")
        return redirect(url_for("leases"))
    return redirect(url_for("importer"))


@app.errorhandler(413)
def too_large(_):
    flash("Nothing was imported. The file is larger than 5 MB.")
    return redirect(url_for("importer"))


@app.route("/backup")
def backup_page():
    backups = list_backups()
    manual = next((b for b in backups if b["kind"] != "auto"), None)
    return page("Backup, recovery and log", """<div class="card"><h2>Back up</h2><p>A backup is a copy of all your leases, changes, remarks, logo and settings. Keep one outside this computer.</p>
<div class="row"><a class="btn" href="{{url_for('backup_download')}}">Download backup file</a>
<form method="post" action="{{url_for('backup_save')}}"><input type="hidden" name="csrf" value="{{csrf}}"><button class="alt">Save a backup in the backups folder</button></form></div>
<p style="color:#52607a;margin:10px 0 0">{% if manual %}Last backup you made: {{manual.saved}} ({{manual.leases}} leases).{% else %}You have not made a backup yet.{% endif %}
The app also saves one automatically before every delete, import and restore (the newest {{keep}} are kept).</p></div>
<div class="card"><h2>Recover</h2>{% if backups %}<table><tr><th>Saved</th><th>Reason</th><th>Type</th><th style="text-align:right">Leases</th><th></th></tr>
{% for b in backups %}<tr><td style="white-space:nowrap">{{b.saved}}</td><td>{{b.reason}}</td><td>{{kinds[b.kind]}}</td><td style="text-align:right">{{b.leases}}</td>
<td style="text-align:right;white-space:nowrap"><a href="{{url_for('backup_restore', name=b.name)}}">Restore</a> &middot; <a href="{{url_for('backup_file', name=b.name)}}">Download</a></td></tr>{% endfor %}</table>
{% else %}<p>No saved backups yet.</p>{% endif %}
<form method="post" action="{{url_for('backup_upload')}}" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{{csrf}}"><p style="margin:14px 0 6px;font-weight:600">Or restore from a backup file</p>
<div class="row"><input type="file" name="file" accept=".json,application/json" required style="max-width:360px"><button class="alt">Check the file</button></div></form>
<p style="color:#52607a">Restoring shows what is in the backup first. Your current data is saved before it is replaced, so a restore can be undone.</p></div>
<div class="card"><div class="row" style="justify-content:space-between"><h2 style="margin:0">Activity log</h2><a class="btn alt" href="{{url_for('log_download')}}">Download log</a></div>
<table style="margin-top:10px"><tr><th>Time</th><th>Action</th><th>Detail</th></tr>{% for t,a,d in rows %}<tr><td style="white-space:nowrap">{{t}}</td><td>{{a}}</td><td>{{d}}</td></tr>
{% else %}<tr><td colspan="3">Nothing recorded yet.</td></tr>{% endfor %}</table>
<p style="color:#52607a;margin:10px 0 0">Also saved as lease_manager.log next to the app. It records what happened and when, with lease IDs but no amounts. Showing the latest 50.</p></div>""",
                backups=backups, manual=manual, kinds=BACKUP_KINDS, keep=KEEP_AUTO, rows=read_log(50))


@app.post("/backup/save")
def backup_save():
    name = make_backup("Manual backup", "manual")
    log("Backup", f"Manual backup saved as {name}")
    flash(f"Backup saved in the backups folder as {name}.")
    return redirect(url_for("backup_page"))


@app.route("/backup/download")
def backup_download():
    log("Backup", "Backup file downloaded")
    body = json.dumps(envelope(current_data(), "Downloaded backup", "manual"), indent=1).encode("utf-8")
    return send_file(io.BytesIO(body), as_attachment=True, mimetype="application/json",
                     download_name=f"lease_manager_backup_{datetime.now():%Y%m%d-%H%M%S}.json")


@app.route("/backup/file")
def backup_file():
    name = request.args.get("name", "")
    if not BACKUP_NAME.match(name) or not (backup_dir() / name).is_file():
        abort(404)
    return send_file(backup_dir() / name, as_attachment=True, mimetype="application/json", download_name=name)


@app.route("/log/download")
def log_download():
    f = log_file()
    body = f.read_bytes() if f.exists() else b""
    return send_file(io.BytesIO(body), as_attachment=True, mimetype="text/plain", download_name="lease_manager.log")


@app.post("/backup/upload")
def backup_upload():
    upload = request.files.get("file")
    try:
        raw = upload.read(50 * 1024 * 1024 + 1)
        env, data = check_backup(raw)
    except (ValueError, AttributeError) as e:
        flash(str(e) if isinstance(e, ValueError) else "Choose a backup file.")
        return redirect(url_for("backup_page"))
    env["reason"], env["kind"] = f"Uploaded {upload.filename}"[:120], "upload"
    name = write_backup(env, "upload")
    log("Backup", f"Backup file {upload.filename} checked and kept")
    return redirect(url_for("backup_restore", name=name))


@app.route("/backup/restore", methods=["GET", "POST"])
def backup_restore():
    name = request.args.get("name", "")
    if not BACKUP_NAME.match(name) or not (backup_dir() / name).is_file():
        abort(404)
    try:
        env, data = check_backup((backup_dir() / name).read_bytes())
    except ValueError as e:
        flash(str(e))
        return redirect(url_for("backup_page"))
    if request.method == "POST":
        if request.form.get("confirm", "").strip() != "RESTORE":
            flash("Type RESTORE to confirm.")
        else:
            safety = make_backup(f"Before restoring {name}")
            save(data)
            log("Restore", f"Restored {name} ({len(data['leases'])} leases); previous data saved as {safety}")
            flash(f"Restored {len(data['leases'])} leases. Your previous data was saved as {safety}, so you can undo this.")
            return redirect(url_for("dashboard"))
    now = current_data()
    return page("Restore a backup", """<div class="card" style="max-width:700px"><h2>Replace your data with this backup?</h2>
<table><tr><td>Saved</td><td>{{env.saved.replace('T',' ')[:16]}}</td></tr><tr><td>Reason</td><td>{{env.reason}}</td></tr><tr><td>Entity</td><td>{{data.settings.entity}}</td></tr>
<tr><td>Period</td><td>{{data.settings.period_start}} to {{data.settings.period_end}}</td></tr>
<tr><td>Leases in the backup</td><td>{{data.leases|length}}: {{ids}}</td></tr><tr><td>Leases now</td><td>{{now.leases|length}}</td></tr></table>
<p>Your current data is saved first, so you can restore it again if this was a mistake.</p>
<form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><label>Type RESTORE to confirm<input name="confirm" autocomplete="off" required></label>
<div class="row" style="margin-top:14px;justify-content:flex-end"><a class="btn alt" href="{{url_for('backup_page')}}">Cancel</a><button style="background:#a01222;border-color:#a01222">Restore this backup</button></div></form></div>""",
                env=env, data=data, now=now, ids=", ".join(l["id"] for l in data["leases"][:30]) + (" ..." if len(data["leases"]) > 30 else ""))


@app.route("/logo")
def logo():
    data = load()
    if not data.get("logo"):
        abort(404)
    return send_file(io.BytesIO(base64.b64decode(data["logo"])), mimetype="image/png")


@app.route("/settings", methods=["GET", "POST"])
def settings():
    data = load()
    if request.method == "POST":
        try:
            s = {k: request.form.get(k, "").strip()[:100] for k in data["settings"]}
            check_period(pdate(s["period_start"]), pdate(s["period_end"]))
            upload = request.files.get("logo")
            if upload and upload.filename:
                data["logo"] = read_logo(upload.read(2 * 1024 * 1024 + 1))
            elif request.form.get("remove_logo"):
                data.pop("logo", None)
            data["settings"] = s
            save(data)
            log("Settings", f"Settings saved; period {s['period_start']} to {s['period_end']}")
            flash("Settings saved.")
            return redirect(url_for("settings"))
        except ValueError as e:
            flash(str(e))
    return page("Settings", """<form method="post" class="card" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{{csrf}}"><div class="grid">
<label>Entity name<input name="entity" value="{{st.entity}}" required></label><label>Currency<input name="currency" value="{{st.currency}}" required></label>
<label>Period start<input type="date" name="period_start" value="{{st.period_start}}"></label><label>Period end<input type="date" name="period_end" value="{{st.period_end}}"></label></div>
<h2 style="margin-top:20px">Company logo</h2>{% if has_logo %}<p><img src="{{url_for('logo')}}" alt="Current logo" style="max-width:240px;max-height:100px;border:1px solid #dde3ec;padding:6px"></p>
<label><input type="checkbox" name="remove_logo" value="1" style="width:auto;min-height:0;margin-right:8px">Remove logo</label>{% endif %}
<label style="max-width:420px">Upload a logo (PNG or JPG, up to 2 MB)<input type="file" name="logo" accept=".png,.jpg,.jpeg,image/png,image/jpeg"></label>
<p>The logo appears in the menu, the PDF report and the Excel workbook.</p><p><button>Save settings</button></p></form>
<form method="post" class="card" id="accounts" action="{{url_for('account_codes')}}"><input type="hidden" name="csrf" value="{{csrf}}"><h2>Account codes for the journal file (optional)</h2>
<div class="grid">{% for n in names %}<label>{{n}}<input name="code{{loop.index0}}" value="{{codes.get(n, '')}}" maxlength="30"></label>{% endfor %}</div><p><button>Save account codes</button></p></form>""",
                names=ACCOUNTS, codes=data.get("accounts", {}))


@app.post("/settings/accounts")
def account_codes():
    data = load()
    codes = {n: request.form.get(f"code{i}", "").strip()[:30] for i, n in enumerate(ACCOUNTS)}
    data["accounts"] = {n: v for n, v in codes.items() if v}
    save(data)
    log("Settings", "Account codes saved")
    flash("Account codes saved.")
    return redirect(url_for("settings"))


# ---------------------------------------------------------------- self-test
def selftest():
    data = sample_data()
    res = run_all(data["leases"])
    near = lambda a, b, tol=0.01: abs(a - b) <= tol
    checks = []
    for x in res:
        last = x["rows"][-1]
        checks.append((f"{x['lease']['id']}: balances clear at lease end",
                       all(near(last[b], 0) for b in BAL)))
    account = {"liab": ("Lease liability", -1), "rou": ("Right-of-use asset", 1), "ni": ("Net investment in lease", 1)}
    for bal, (name, sign) in account.items():
        for pe in (date(2025, 12, 31), date(2026, 12, 31), date(2028, 6, 30)):
            books = sum(sign * j["amount"] * ((j["dr"] == name) - (j["cr"] == name))
                        for x in res for j in x["journals"] if j["date"] <= pe)
            sched = sum(balance_at(x, bal, pe) for x in res)
            checks.append((f"{name} journals agree to schedules at {pe}", near(books, sched, 1)))
    one = clean(dict(id="T1", role="lessee", start="2026-01-01", end="2026-12-31", rent=1000, freq="12",
                     timing="arrears", rate=10))
    checks.append(("Single payment of 12,000 in a year at 10% = 10,909.09 (to the day)",
                   near(run_lease(one)["rows"][0]["liab_add"], 12000 / 1.1 ** (364 / 365))))
    rep = report(res, date(2026, 1, 1), date(2026, 12, 31))
    checks.append(("Current + non-current = lease liability",
                   near(rep["heads"]["current"] + rep["heads"]["noncurrent"], rep["heads"]["liab"])))
    checks.append(("Excel and PDF are produced", export_excel(res, data["settings"]).getbuffer().nbytes > 5000
                   and export_pdf(res, data["settings"]).getbuffer().nbytes > 3000))
    for name, ok in checks:
        print("PASS" if ok else "FAIL", name)
    print(f"{sum(ok for _, ok in checks)}/{len(checks)} checks passed")
    return all(ok for _, ok in checks)


# ---------------------------------------------------------------- desktop window (PyQt6)
STYLE = """
QWidget{font-family:'Segoe UI','Helvetica Neue',Arial,sans-serif;font-size:13px;color:#17233b}
QMainWindow,QScrollArea,QDialog{background:#f4f6fa}
#nav{background:#152c4c}#nav QLabel{color:#fff;font-size:17px;font-weight:600;padding:4px 10px}
#navlist{background:#152c4c;border:0;outline:0}
#navlist::item{color:#c5d2e6;padding:11px 14px;border-radius:8px;margin:2px 0}
#navlist::item:selected{background:#26456e;color:#fff;font-weight:600}
#card{background:#fff;border:1px solid #dde3ec;border-radius:10px}
#kpi{font-size:24px;font-weight:700}#muted{color:#52607a}#title{font-size:22px;font-weight:700}
#h2{font-size:15px;font-weight:700}#msg{background:#fdf0d5;color:#6b4200;border-radius:8px;padding:10px}
#preview{background:#eaf1fa;border:1px solid #c9d9ee;border-radius:10px}
QPushButton{background:#1d5a9e;color:#fff;border:1px solid #1d5a9e;border-radius:8px;padding:8px 16px;font-weight:600}
QPushButton:hover{background:#174b85}QPushButton:disabled{background:#b7c1d3;border-color:#b7c1d3}
QPushButton[flat="true"],QPushButton#alt{background:#fff;color:#1d5a9e}
QPushButton#danger{background:#a01222;border-color:#a01222}
QLineEdit,QComboBox,QPlainTextEdit,QDateEdit{background:#fff;border:1px solid #b7c1d3;border-radius:6px;padding:6px}
QTableWidget,QTreeWidget{background:#fff;alternate-background-color:#f8fafc;border:1px solid #dde3ec;gridline-color:#e6eaf1}
QHeaderView::section{background:#eef2f8;color:#52607a;border:0;border-bottom:1px solid #dde3ec;padding:6px;font-weight:600}
QTabWidget::pane{border:1px solid #dde3ec;background:#fff;border-radius:6px}
QTabBar::tab{padding:9px 18px;color:#52607a;font-weight:600}QTabBar::tab:selected{color:#1d5a9e;border-bottom:2px solid #1d5a9e}
QGroupBox{background:#fff;border:1px solid #dde3ec;border-radius:10px;margin-top:14px;padding:14px 12px 10px}
QGroupBox::title{subcontrol-origin:margin;left:12px;padding:0 6px;font-weight:700}
"""


def build_qt():
    """Create the desktop window classes. PyQt6 is imported here, so the rest of the app works without it."""
    from PyQt6.QtCore import Qt, QTimer, QUrl
    from PyQt6.QtGui import QDesktopServices, QPixmap
    from PyQt6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
                                 QFrame, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QLayout, QListWidget,
                                 QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QScrollArea,
                                 QStackedWidget, QStyle, QTableWidget, QTableWidgetItem, QTabWidget, QTreeWidget,
                                 QTreeWidgetItem, QVBoxLayout, QWidget)
    RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter

    # ---- small helpers
    def clear_layout(lay):
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                clear_layout(item.layout())

    def label(text, name=None, wrap=True):
        w = QLabel(text)
        if name:
            w.setObjectName(name)
        w.setWordWrap(wrap)
        return w

    def button(text, slot=None, kind=None, icon=None, tip=None):
        b = QPushButton(text)
        if kind:
            b.setObjectName(kind)
        if icon:  # the icons that come with Qt, so nothing extra to install
            b.setIcon(QApplication.style().standardIcon(getattr(QStyle.StandardPixmap, icon)))
        b.setToolTip(tip or text)
        if slot:
            b.clicked.connect(lambda _=False: slot())
        return b

    def row_of(*widgets, stretch=True):
        box = QHBoxLayout()
        for w in widgets:
            box.addWidget(w)
        if stretch:
            box.addStretch(1)
        return box

    def card(*items, title=None):
        f = QFrame()
        f.setObjectName("card")
        lay = QVBoxLayout(f)
        lay.setContentsMargins(16, 14, 16, 14)
        if title:
            lay.addWidget(label(title, "h2"))
        for it in items:
            lay.addLayout(it) if isinstance(it, QLayout) else lay.addWidget(it)
        return f

    def table(headers, rows, right=(), height=True, fit=True):
        t = QTableWidget(len(rows), len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        t.setAlternatingRowColors(True)
        for i, row in enumerate(rows):
            for j, v in enumerate(row):
                it = QTableWidgetItem("" if v is None else str(v))
                if j in right:
                    it.setTextAlignment(RIGHT)
                t.setItem(i, j, it)
        if fit:
            t.resizeColumnsToContents()
        t.horizontalHeader().setStretchLastSection(True)
        if height:  # a small table shows all its rows; the page scrolls instead
            t.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            t.setFixedHeight(t.horizontalHeader().height() + 30 + sum(t.rowHeight(i) for i in range(len(rows))) + 2)
        return t

    def show_error(parent, text):
        QMessageBox.warning(parent, "Lease Manager", text)

    def show_info(parent, text):
        QMessageBox.information(parent, "Lease Manager", text)

    def confirm(parent, text):
        return QMessageBox.question(parent, "Lease Manager", text) == QMessageBox.StandardButton.Yes

    def open_path(path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def open_contract_folder():
        contracts_dir().mkdir(parents=True, exist_ok=True)
        open_path(contracts_dir())

    def attach_contracts(parent, lid):
        """Choose one or more contract files and keep a copy of each in the contracts folder."""
        paths, _ = QFileDialog.getOpenFileNames(parent, f"Choose contract files for {lid}", str(Path.home()),
                                                "Contracts (" + " ".join("*" + e for e in CONTRACT_TYPES) + ")")
        added = 0
        for path in paths:
            try:
                add_contract(lid, path)
                added += 1
            except (ValueError, OSError) as e:
                show_error(parent, f"{Path(path).name}: {e}")
        if added:
            show_info(parent, f"{added} contract{'s' if added > 1 else ''} copied to the contracts folder for {lid}.")
        return added

    def view_contract(parent, lid):
        entries = contract_list(load(), lid)
        if not entries:
            return show_info(parent, f"No contract is attached to {lid} yet. Use Attach contract.")
        pick = entries[-1]
        if len(entries) > 1:
            names = [f"{e['original']}  ({e['added'][:10]})" for e in entries]
            choice, ok = QInputDialog.getItem(parent, "View contract", "Choose a contract:", names, len(names) - 1, False)
            if not ok:
                return
            pick = entries[names.index(choice)]
        path = contract_path(lid, pick)
        if not path.is_file():
            return show_error(parent, "The contract copy is missing from the contracts folder.")
        open_path(path)

    class Busy:
        def __enter__(self):
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        def __exit__(self, *a):
            QApplication.restoreOverrideCursor()

    def save_file(parent, buf, name, kinds):
        """Ask where to save a generated file, write it, and offer to open it."""
        path, _ = QFileDialog.getSaveFileName(parent, "Save as", str(Path.home() / name), kinds)
        if not path:
            return None
        Path(path).write_bytes(buf.getvalue() if hasattr(buf, "getvalue") else buf)
        if confirm(parent, f"Saved to {path}\n\nOpen it now?"):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        return path

    def num_text(v):
        return str(int(v)) if isinstance(v, float) and v == int(v) else str(v)

    class Page(QScrollArea):
        """A screen of the app. refresh() rebuilds it from the data file."""
        title = ""

        def __init__(self, win):
            super().__init__()
            self.win = win
            self.setWidgetResizable(True)
            self.setFrameShape(QFrame.Shape.NoFrame)
            host = QWidget()
            outer = QVBoxLayout(host)
            outer.setContentsMargins(24, 6, 24, 24)
            outer.setSpacing(14)
            self.top = QVBoxLayout()  # built once, kept when the screen is rebuilt
            self.lay = QVBoxLayout()  # rebuilt by every refresh
            self.lay.setSpacing(14)
            outer.addLayout(self.top)
            outer.addLayout(self.lay)
            self.setWidget(host)

        def reset(self):
            clear_layout(self.lay)

        def done(self):
            self.lay.addStretch(1)

        def refresh(self):
            pass

        def guarded(self, fn):
            """Run an action and show a plain message if the engine rejects the data."""
            try:
                fn()
            except (ValueError, KeyError, OverflowError, StopIteration) as e:
                show_error(self, str(e) or "This could not be done.")

    # ---- Dashboard
    class Dashboard(Page):
        title = "Dashboard"

        def refresh(self):
            self.reset()
            data, res, ps, pe = computed()
            if not res:
                self.lay.addWidget(card(label("Add your first lease, or import a file of leases."),
                                        row_of(button("Add a lease", self.win.add_lease), button("Import data", lambda: self.win.go("Import data"), "alt")),
                                        title="No leases yet"))
                return self.done()
            rep = report(res, ps, pe)
            h, today = rep["heads"], date.today()
            count = {k: sum(1 for x in res if x["kind"] == k and status(x, pe) == "Active") for k in ("lessee", "finance", "operating")}
            self.lay.addLayout(row_of(button("Add lease", self.win.add_lease), button("Export", lambda: self.win.go("Reports and export"), "alt"),
                                      button("Change period", lambda: self.win.go("Settings"), "alt")))
            kp = QGridLayout()
            tiles = [("Lease liabilities", h["liab"], f"Current {money(h['current'])} · Non-current {money(h['noncurrent'])}"),
                     ("Right-of-use assets", h["rou"], f"Leases as lessee: {count['lessee']}"),
                     ("Net investment in leases", h["ni"], f"Finance leases granted: {count['finance']}"),
                     ("Operating lease income, period", h["income"], f"Operating leases granted: {count['operating']}")]
            for i, (t, v, note) in enumerate(tiles):
                kp.addWidget(card(label(t, "muted"), label(money(v), "kpi"), label(note, "muted")), 0, i)
            self.lay.addLayout(kp)
            mv = QHBoxLayout()
            for i, (name, closing) in enumerate((("Lease liability movement", h["liab"]), ("Right-of-use asset movement", h["rou"]))):
                m = rep["movements"][i]
                rows = [("Opening", money(sum(r[1] for r in m[4])))]
                rows += [(n, money(sum(r[k + 2] for r in m[4]))) for k, n in enumerate(m[3])]
                rows.append(("Closing", money(closing)))
                mv.addWidget(card(table(["", ""], rows, right=(1,)), title=name))
            self.lay.addLayout(mv)
            mat = rep["maturity"]["lessee"]
            top = max(mat) if mat else 0
            bars = QGridLayout()
            for i, (n, v) in enumerate(zip(BUCKETS, mat)):
                bars.addWidget(label(n, "muted"), i, 0)
                bar = QFrame()
                bar.setStyleSheet("background:#2f6bb0;border-radius:3px")
                bar.setFixedHeight(14)
                bar.setFixedWidth(max(2, int(360 * v / top)) if top else 2)
                bars.addWidget(bar, i, 1, Qt.AlignmentFlag.AlignLeft)
                bars.addWidget(label(money(v)), i, 2)
            self.lay.addWidget(card(bars, label(f"Undiscounted total {money(sum(mat))} less finance charges "
                                                f"{money(sum(mat) - h['liab'])} = liability {money(h['liab'])}", "muted"),
                                    title="Payments due after period end (as lessee)"))
            soon = attention(res, today)
            rows = [(i, p, r, e, f"{d}{'  OVERDUE' if late else ''}") for d, i, p, r, e, late in soon]
            tab = table(["Lease", "Property", "Role", "Event", "Date"], rows)
            tab.cellDoubleClicked.connect(lambda r, c: self.win.open_lease(soon[r][1]))
            self.lay.addWidget(card(tab if soon else label("Nothing due."), label(f"Counted from today, {today}. Double-click a row to open the lease.", "muted"),
                                    title="Needs attention in the next 90 days"))
            self.done()

    # ---- Leases register
    class Leases(Page):
        title = "Leases"
        COLS = ["Lease", "Role", "Property", "Counterparty", "Ends", "Review", "Monthly rent", "IBR or rate %", "Lease payments",
                "Finance cost", "Depreciation", "Right-of-use asset", "Lease liability", "Net investment", "Status", "Contract", "Remarks"]

        def __init__(self, win):
            super().__init__(win)
            self.q, self.role, self.status, self.prop = QLineEdit(), QComboBox(), QComboBox(), QComboBox()
            self.q.setPlaceholderText("Search ID, property, tenant, remarks")
            self.role.addItems(["All", "lessee", "lessor"])
            self.status.addItems(["All", "Active", "Not started", "Expired", "Terminated"])
            self.q.textChanged.connect(lambda _: self.fill())
            for c in (self.role, self.status, self.prop):
                c.currentIndexChanged.connect(lambda _: self.fill())
            self.built = False
            bar = QHBoxLayout()
            for text, w in (("Search", self.q), ("Role", self.role), ("Status", self.status), ("Property", self.prop)):
                bar.addWidget(QLabel(text))
                bar.addWidget(w)
            bar.addWidget(button("Clear", self.clear, "alt"))
            self.top.addLayout(bar)

        def args(self):
            pick = lambda c: "" if c.currentText() == "All" else c.currentText()
            return {"q": self.q.text(), "role": pick(self.role), "status": pick(self.status), "property": pick(self.prop)}

        def refresh(self):
            self.reset()
            data, res, ps, pe = computed()
            props = sorted({x["lease"]["property"] for x in res if x["lease"]["property"]})
            keep = self.prop.currentText()
            self.prop.blockSignals(True)
            self.prop.clear()
            self.prop.addItems(["All"] + props)
            self.prop.setCurrentIndex(max(self.prop.findText(keep), 0))
            self.prop.blockSignals(False)
            actions = row_of(button("Add lease", self.win.add_lease, icon="SP_FileDialogNewFolder", tip="Add a lease"),
                             button("Open", self.open_selected, "alt", icon="SP_DialogOpenButton", tip="Open the selected lease"),
                             button("Change", lambda: self.on_selected(self.win.change_lease), "alt", icon="SP_BrowserReload", tip="Change the terms of the selected lease"),
                             button("Edit", lambda: self.on_selected(self.win.edit_lease), "alt", icon="SP_FileDialogContentsView", tip="Edit the original terms"),
                             button("Attach contract", lambda: self.on_selected(self.attach), "alt", icon="SP_FileLinkIcon", tip="Keep a copy of the contract for the selected lease"),
                             button("View contract", lambda: self.on_selected(lambda lid: view_contract(self, lid)), "alt", icon="SP_FileIcon", tip="Open the contract of the selected lease"),
                             button("Contracts folder", open_contract_folder, "alt", icon="SP_DirIcon", tip="Open the folder that keeps the contract copies"),
                             button("Delete", lambda: self.on_selected(self.win.delete_lease), "danger", icon="SP_TrashIcon", tip="Delete the selected lease"),
                             button("Export this list to Excel", self.export, "alt", icon="SP_DialogSaveButton", tip="Save the list as an Excel file"))
            self.lay.addLayout(actions)
            self.info = label("", "muted")
            self.lay.addWidget(self.info)
            self.holder = QVBoxLayout()
            self.lay.addLayout(self.holder)
            self.foot = label("", "muted")
            self.lay.addWidget(self.foot)
            self.built = True
            self.fill()

        def clear(self):
            self.q.clear()
            for c in (self.role, self.status, self.prop):
                c.setCurrentIndex(0)

        def rows(self):
            data, res, ps, pe = computed()
            return data, lease_rows(res, ps, pe, self.args()), len(res), ps, pe

        def fill(self):
            if not self.built:
                return
            data, rows, count, ps, pe = self.rows()
            clear_layout(self.holder)
            body = []
            for r in rows:
                l = r["l"]
                paid = r["received"] if l["role"] == "lessor" else r["paid"]
                body.append((r["id"], r["role"], r["place"], l["counterparty"], r["end"], r["review"], money(r["rent"]),
                             "-" if r["ibr"] is None else f"{r['ibr'] * 100:.2f}", money(paid), money(r["interest"]), money(r["dep"]),
                             money(r["rou"]), money(r["liab"]), money(r["ni"]), r["status"],
                             (f"\U0001F4CE {n}" if (n := len(contract_list(data, r["id"]))) else "-"), ("Note: " + r["remarks"])[:60] if r["remarks"] else ""))
            self.table = table(self.COLS, body, right=(6, 7, 8, 9, 10, 11, 12, 13), height=False)
            self.table.setMinimumHeight(360)
            self.table.cellDoubleClicked.connect(lambda r, c: self.open_selected())
            self.holder.addWidget(self.table)
            self.ids = [r["id"] for r in rows]
            tot = {k: sum(r[k] for r in rows) for k in ("paid", "received", "interest", "dep", "rou", "liab", "ni")}
            self.info.setText(f"{len(rows)} of {count} leases · balances at {pe}")
            self.foot.setText(f"Total of leases shown: paid {money(tot['paid'])}, received {money(tot['received'])}, finance cost {money(tot['interest'])}, "
                              f"depreciation {money(tot['dep'])}, right-of-use {money(tot['rou'])}, liability {money(tot['liab'])}, "
                              f"net investment {money(tot['ni'])}. Payments, finance cost and depreciation are for {ps} to {pe}.")

        def selected(self):
            r = self.table.currentRow()
            return self.ids[r] if 0 <= r < len(self.ids) else None

        def on_selected(self, fn):
            lid = self.selected()
            if lid:
                fn(lid)
            else:
                show_info(self, "Select a lease in the list first.")

        def open_selected(self):
            self.on_selected(self.win.open_lease)

        def attach(self, lid):
            if attach_contracts(self, lid):
                self.win.refresh_all()

        def export(self):
            data, rows, count, ps, pe = self.rows()
            save_file(self, register_xlsx(data, rows, ps, pe), f"Lease_register_{pe}.xlsx", "Excel workbook (*.xlsx)")

    # ---- Add / edit lease
    class LeaseForm(QDialog):
        def __init__(self, win, old=None):
            super().__init__(win)
            self.win, self.old, self.saved_id = win, old, None
            self.setWindowTitle("Edit lease" if old else "Add lease")
            self.resize(1000, 760)
            data = load()
            self.ids = {"lessee": next_id(data["leases"], "L-"), "lessor": next_id(data["leases"], "R-")}
            vals = {k: "" for k in FIELDS}
            vals.update(role="lessee", id=self.ids["lessee"])
            if old:
                vals = {k: ("" if k in NUM and old[k] == 0 else num_text(old[k])) for k in FIELDS}
            self.w, self.rows, self.on = {}, {}, {}
            top = QVBoxLayout(self)
            self.role_buttons = {}
            roles = QHBoxLayout()
            roles.addWidget(QLabel("<b>We are the</b>"))
            for v, t in (("lessee", "Lessee (we rent it)"), ("lessor", "Lessor (we let it)")):
                rb = QRadioButton(t)
                rb.setChecked(vals["role"] == v)
                rb.toggled.connect(lambda on, v=v: on and self.role_changed(v))
                self.role_buttons[v] = rb
                roles.addWidget(rb)
            roles.addStretch(1)
            top.addLayout(roles)
            main = QHBoxLayout()
            left = QVBoxLayout()
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            inner = QWidget()
            lv = QVBoxLayout(inner)
            options = {k: list(v.items()) for k, v in CHOICE_TEXT.items()}
            classes = ASSET_CLASSES + ([vals["asset_class"]] if vals["asset_class"] not in ["", *ASSET_CLASSES] else [])
            options["asset_class"] = [("", "Choose")] + [(c, c) for c in classes]
            heads = [(l["id"], f"{l['id']} {l['property']} {l['unit']}") for l in data["leases"] if l["role"] == "lessee"]
            if vals["head_lease"] and vals["head_lease"] not in [h for h, _ in heads]:
                heads.append((vals["head_lease"], vals["head_lease"] + " (not found)"))
            options["head_lease"] = [("", "Not a sublease")] + heads
            self.shows = {}
            for title, fields in FORM:
                box = QGroupBox(title)
                form = QFormLayout(box)
                for k, text, show, need in fields:
                    if k in options:
                        w = QComboBox()
                        for v, t in options[k]:
                            w.addItem(t, v)
                        w.setCurrentIndex(max(w.findData(vals[k]), 0))
                        w.currentIndexChanged.connect(lambda _: self.changed())
                    else:
                        w = QLineEdit(vals[k])
                        if k in ("start", "end", "review_date"):
                            w.setPlaceholderText("YYYY-MM-DD")
                        if k == "id" and old:
                            w.setReadOnly(True)
                        w.textChanged.connect(lambda _: self.changed())
                    lab = QLabel(text + (" *" if need else ""))
                    form.addRow(lab, w)
                    self.w[k], self.rows[k], self.shows[k] = w, lab, show
                lv.addWidget(box)
            box = QGroupBox("Remarks or comments (optional)")
            bl = QVBoxLayout(box)
            self.remarks = QPlainTextEdit(vals["remarks"])
            self.remarks.setFixedHeight(70)
            bl.addWidget(self.remarks)
            lv.addWidget(box)
            lv.addWidget(QLabel("* Required"))
            scroll.setWidget(inner)
            left.addWidget(scroll)
            main.addLayout(left, 3)
            self.preview = QLabel()
            self.preview.setObjectName("preview")
            self.preview.setWordWrap(True)
            self.preview.setAlignment(Qt.AlignmentFlag.AlignTop)
            self.preview.setMargin(14)
            self.preview.setMinimumWidth(260)
            main.addWidget(self.preview, 1)
            top.addLayout(main)
            top.addLayout(row_of(button("Save lease", self.save), button("Cancel", self.reject, "alt")))
            self.timer = QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.timeout.connect(self.update_preview)
            self.layout_rows()
            self.update_preview()

        def role(self):
            return "lessor" if self.role_buttons["lessor"].isChecked() else "lessee"

        def text(self, k):
            w = self.w[k]
            return w.currentData() if isinstance(w, QComboBox) else w.text().strip()

        def role_changed(self, v):
            if not self.old and self.text("id") in self.ids.values():
                self.w["id"].setText(self.ids[v])
            self.changed()

        def changed(self):
            self.layout_rows()
            self.timer.start(350)

        def layout_rows(self):
            if "head_lease" not in self.w or "exemption" not in self.w:
                return
            lessor = self.role() == "lessor"
            finance = lessor and self.text("classification") == "finance"
            sub = lessor and self.text("head_lease") != ""
            exempt = not lessor and self.text("exemption") != "none"
            shows = {"all": True, "lessee": not lessor, "lessor": lessor, "finance": finance, "sublet": finance and sub,
                     "owned": finance and not sub, "rated": finance or (not lessor and not exempt), "restore": not lessor and not exempt}
            for k, show in self.shows.items():
                on = shows[show]
                self.on[k] = on
                self.w[k].setVisible(on)
                self.rows[k].setVisible(on)
            self.rows["rate"].setText(("Implicit rate % a year (0 = solve it)" if lessor else "IBR % a year") + ("" if lessor else " *"))
            self.rows["incentive"].setText("Incentives paid to tenant" if lessor else "Incentives received")

        def values(self):
            vals = {"role": self.role(), "remarks": self.remarks.toPlainText()}
            for k in self.w:
                vals[k] = self.text(k) if self.on.get(k) else ""
            return vals

        def update_preview(self):
            v = self.values()
            if not all(v.get(k) for k in ("start", "end", "rent")):
                self.preview.setText("<b>Preview before saving</b><br><br>Enter the dates and rent to see the effect.")
                return
            try:
                lease, _, res = draft_lease(v, self.old, load())
                body = "".join(f"<tr><td>{t}</td><td align='right'><b>{money(a)}</b></td></tr>" for t, a in preview_rows(res))
                extra = f"<p>Implicit rate {res['rate'] * 100:.2f}%</p>" if res["kind"] == "finance" and not lease["rate"] else ""
                self.preview.setText(f"<b>Preview before saving</b><table cellpadding=4 width='100%'>{body}</table>{extra}")
            except (ValueError, KeyError, OverflowError, StopIteration) as e:
                self.preview.setText(f"<b>Preview before saving</b><br><br><span style='color:#8a3b00'>{escape(str(e))}</span>")

        def save(self):
            data = load()
            try:
                lease, others, _ = draft_lease(self.values(), self.old, data)
            except (ValueError, KeyError, OverflowError, StopIteration) as e:
                return show_error(self, str(e) or "Check the details.")
            data["leases"] = others + [lease]
            save(data)
            log("Edit" if self.old else "Add", f"Lease {lease['id']} ({lease['role']}) saved")
            self.saved_id = lease["id"]
            self.accept()

    # ---- Change a lease
    class ChangeDialog(QDialog):
        FIELDS = [("end", "New end date (YYYY-MM-DD)", "term space"), ("rent", "New monthly rent", "review term space"),
                  ("rate", "New IBR % a year", "term space"), ("pct", "Space given up %", "space"),
                  ("fee", "Termination fee", "end"), ("amount", "Amount", "variable impairment")]

        def __init__(self, win, lid):
            super().__init__(win)
            self.win, self.lid, self.token, self.applied = win, lid, None, False
            data, res, ps, pe = computed()
            self.x = next(x for x in res if x["lease"]["id"] == lid)
            self.l = find_lease(data, lid)
            self.kind = self.x["kind"]
            self.setWindowTitle(f"Change lease {lid}")
            self.resize(900, 760)
            top = QVBoxLayout(self)
            box = QGroupBox("1. What changed?")
            form = QFormLayout(box)
            self.type = QComboBox()
            for t in KIND_CHANGES[self.kind]:
                self.type.addItem(CHANGE_TYPES[t], t)
            self.type.currentIndexChanged.connect(lambda _: self.type_changed())
            form.addRow("Type", self.type)
            self.dates = QComboBox()
            for d in change_dates(self.l):
                self.dates.addItem(f"{d:%d %b %Y}", d.isoformat())
            self.date_text = QLineEdit()
            self.date_text.setPlaceholderText("YYYY-MM-DD")
            self.date_label = QLabel("Effective date")
            form.addRow(self.date_label, self.dates)
            form.addRow("", self.date_text)
            self.f, self.flabel = {}, {}
            for k, text, when in self.FIELDS:
                if k == "rate" and self.kind != "lessee":
                    continue
                self.f[k] = QLineEdit()
                self.flabel[k] = QLabel(text)
                form.addRow(self.flabel[k], self.f[k])
            self.remarks = QPlainTextEdit()
            self.remarks.setFixedHeight(60)
            form.addRow("Reason and remarks", self.remarks)
            self.help = label("", "muted")
            form.addRow(self.help)
            top.addWidget(box)
            now = "   |   ".join(f"{t}: <b>{v}</b>" for t, v in current_terms(self.x, date.today()))
            top.addWidget(label("The lease now:   " + now, "preview"))
            self.effect = QVBoxLayout()
            holder = QWidget()
            holder.setLayout(self.effect)
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setWidget(holder)
            top.addWidget(sc, 1)
            self.apply_button = button("Apply change", self.apply)
            self.apply_button.setEnabled(False)
            top.addLayout(row_of(button("Preview effect", self.preview, "alt"), self.apply_button, button("Cancel", self.reject, "alt")))
            for w in list(self.f.values()) + [self.date_text]:
                w.textChanged.connect(lambda _: self.stale())
            self.remarks.textChanged.connect(self.stale)
            self.dates.currentIndexChanged.connect(lambda _: self.stale())
            self.type_changed()

        def current_type(self):
            return self.type.currentData()

        def type_changed(self):
            t = self.current_type()
            periodic = t in DATED_BY_PERIOD
            self.dates.setVisible(periodic)
            self.date_text.setVisible(not periodic)
            for k, text, when in self.FIELDS:
                if k in self.f:
                    on = t in when.split()
                    self.f[k].setVisible(on)
                    self.flabel[k].setVisible(on)
            self.help.setText(CHANGE_HELP[self.kind][t])
            self.stale()

        def stale(self):
            if self.token is not None:
                self.token = None
                self.apply_button.setEnabled(False)
                clear_layout(self.effect)
                self.effect.addWidget(label("You edited the details. Preview again before applying.", "msg"))

        def form_values(self):
            t = self.current_type()
            f = {k: "" for k in ("type", "date", "end", "rent", "rate", "pct", "fee", "amount", "remarks")}
            f["type"] = t
            f["date"] = (self.dates.currentData() or "") if t in DATED_BY_PERIOD else self.date_text.text().strip()
            for k, w in self.f.items():
                if w.isVisibleTo(self):
                    f[k] = w.text().strip()
            f["remarks"] = self.remarks.toPlainText()
            return f

        def compute(self):
            data, res, ps, pe = computed()
            c = read_change(self.l, self.form_values())
            new = copy.deepcopy(data)
            find_lease(new, self.lid)["changes"].append(c)
            after = next(y for y in run_all(new["leases"]) if y["lease"]["id"] == self.lid)
            token = hashlib.sha256(json.dumps([self.lid, c, data["leases"]], sort_keys=True).encode()).hexdigest()
            return data, new, c, token, change_effect(self.x, after, c, pe.month)

        def preview(self):
            try:
                data, new, c, token, eff = self.compute()
            except (ValueError, OverflowError, StopIteration) as e:
                return show_error(self, str(e) or "This change cannot be applied.")
            self.token = token
            clear_layout(self.effect)
            self.effect.addWidget(label("2. Effect of the change", "h2"))
            if eff["balances"]:
                self.effect.addWidget(table(["Balance", "Before", "Effect of change", "After"],
                                            [(n, money(a), money(d), money(b)) for n, a, d, b in eff["balances"]], right=(1, 2, 3)))
            else:
                self.effect.addWidget(label("No balance changes on the effective date. See the effect by year below."))
            self.effect.addWidget(label(f"<b>Gain or (loss):</b> {money(eff['gain'])}"))
            if eff["journals"]:
                self.effect.addWidget(label("Journals caused by the change", "h2"))
                self.effect.addWidget(table(["Debit", "Credit", "Amount"], [(j["dr"], j["cr"], f"{j['amount']:,.2f}") for j in eff["journals"]], right=(2,)))
            self.effect.addWidget(label("3. Increase or (decrease) by year", "h2"))
            if eff["years"]:
                self.effect.addWidget(table(["Year"] + eff["heads"], [(y, *[money(v) for v in vals]) for y, vals in eff["years"]],
                                            right=tuple(range(1, len(eff["heads"]) + 1))))
            else:
                self.effect.addWidget(label("No change to yearly figures."))
            self.apply_button.setEnabled(True)

        def apply(self):
            try:
                data, new, c, token, eff = self.compute()
            except (ValueError, OverflowError, StopIteration) as e:
                return show_error(self, str(e))
            if token != self.token:
                self.stale()
                return show_error(self, "The details changed since your preview. Check the new preview, then apply.")
            save(new)
            log("Change", f"{self.lid}: {CHANGE_TYPES[c['type']]} effective {c['date']} applied")
            self.applied = True
            self.accept()

    def find_lease(data, lid):
        for l in data["leases"]:
            if l["id"] == lid:
                return l
        raise ValueError(f"Lease {lid} was not found")

    # ---- Lease detail
    class Detail(Page):
        title = "Lease"

        def __init__(self, win):
            super().__init__(win)
            self.lid, self.months_of, self.all_dates = None, None, False

        def show_lease(self, lid):
            self.lid, self.months_of, self.all_dates = lid, None, False
            self.refresh()

        def refresh(self):
            self.reset()
            if not self.lid:
                return
            data, res, ps, pe = computed()
            x = next((y for y in res if y["lease"]["id"] == self.lid), None)
            if x is None:
                self.lid = None
                return self.win.go("Leases")
            l = x["lease"]
            row = lease_rows([x], ps, pe, {})[0]
            cards, terms = lease_cards_terms(l, x, row, ps, pe)
            self.lay.addLayout(row_of(button("Back to leases", lambda: self.win.go("Leases"), "alt", icon="SP_ArrowBack"),
                                      button("Change lease", lambda: self.win.change_lease(self.lid), icon="SP_BrowserReload"),
                                      button("Edit original terms", lambda: self.win.edit_lease(self.lid), "alt", icon="SP_FileDialogContentsView"),
                                      button("Attach contract", self.attach, "alt", icon="SP_FileLinkIcon", tip="Keep a copy of the contract for this lease"),
                                      button("View contract", lambda: view_contract(self, self.lid), "alt", icon="SP_FileIcon"),
                                      button("Export Excel", lambda: self.export("xlsx"), "alt", icon="SP_DialogSaveButton"),
                                      button("Export PDF", lambda: self.export("pdf"), "alt", icon="SP_DialogSaveButton"),
                                      button("Delete", lambda: self.win.delete_lease(self.lid), "danger", icon="SP_TrashIcon")))
            kp = QGridLayout()
            for i, (t, v) in enumerate(cards):
                kp.addWidget(card(label(t, "muted"), label(v if isinstance(v, str) else money(v), "kpi")), 0, i)
            self.lay.addLayout(kp)
            self.lay.addWidget(label(f"Balances and rate at {pe}; other figures for {ps} to {pe}.", "muted"))
            tabs = QTabWidget()
            tabs.addTab(self.overview(l, terms), "Overview")
            tabs.addTab(self.schedule(x, pe), "Schedule")
            tabs.addTab(self.changes(l), f"Changes ({len(l['changes'])})" if l["changes"] else "Changes")
            tabs.addTab(self.journals(x, ps, pe), "Journals")
            n = len(contract_list(data, self.lid))
            tabs.addTab(self.contracts(), f"Contracts ({n})" if n else "Contracts")
            tabs.setMinimumHeight(520)
            self.lay.addWidget(tabs)
            self.tabs = tabs
            self.done()

        def overview(self, l, terms):
            w = QWidget()
            g = QGridLayout(w)
            for i, (t, v) in enumerate(terms):
                g.addWidget(label(t, "muted"), i // 3 * 2, i % 3)
                g.addWidget(label(str(v)), i // 3 * 2 + 1, i % 3)
            g.addWidget(label("Remarks", "h2"), len(terms) // 3 * 2 + 3, 0)
            g.addWidget(label(l["remarks"] or "None."), len(terms) // 3 * 2 + 4, 0, 1, 3)
            g.setRowStretch(len(terms) // 3 * 2 + 5, 1)
            return w

        def schedule(self, x, pe):
            w = QWidget()
            v = QVBoxLayout(w)
            years = sorted({financial_year(r["date"], pe.month)[0] for r in x["rows"]})
            pick = QComboBox()
            pick.addItem("Years only", 0)
            for y in years:
                pick.addItem(f"Show months of {y}", y)
            pick.setCurrentIndex(max(pick.findData(self.months_of or 0), 0))
            pick.currentIndexChanged.connect(lambda _: self.set_months(pick.currentData()))
            v.addLayout(row_of(pick))
            for t in schedules(x, pe.month, self.months_of):
                rows = [(r["label"], money(r["opening"]), *[money(m) for m in r["moves"]], money(r["closing"])) for r in t["lines"]]
                v.addWidget(label(t["title"], "h2"))
                v.addWidget(table(["Period", "Opening", *t["heads"], "Closing"], rows, right=tuple(range(1, len(t["heads"]) + 3))))
            if x["kind"] == "lessee":
                v.addWidget(label("Rent paid on or before the start date is part of the right-of-use asset, so it is not in the liability payments.", "muted"))
            v.addStretch(1)
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setWidget(w)
            return sc

        def set_months(self, y):
            self.months_of = y or None
            keep = self.tabs.currentIndex()
            self.refresh()
            self.tabs.setCurrentIndex(keep)

        def changes(self, l):
            w = QWidget()
            v = QVBoxLayout(w)
            if l["changes"]:
                self.chg = table(["Effective", "What changed", "Reason and remarks"], [(c["date"], describe(c), c.get("remarks") or "-") for c in l["changes"]])
                v.addWidget(self.chg)
                v.addLayout(row_of(button("Remove selected change", self.remove_change, "alt")))
            else:
                v.addWidget(label("No changes since the start."))
            v.addStretch(1)
            return w

        def remove_change(self):
            n = self.chg.currentRow()
            if n < 0:
                return show_info(self, "Select a change first.")
            data = load()
            l = find_lease(data, self.lid)
            if not confirm(self, f"Remove this change dated {l['changes'][n]['date']}? The figures will be recalculated."):
                return
            l["changes"].pop(n)
            try:
                run_all(data["leases"])
            except (ValueError, StopIteration) as e:
                return show_error(self, f"Cannot remove: {e}")
            save(data)
            log("Change removed", f"{self.lid}: change {n + 1} removed")
            self.win.refresh_all()

        def journals(self, x, ps, pe):
            w = QWidget()
            v = QVBoxLayout(w)
            allbox = QCheckBox("Show all dates (not only the period)")
            allbox.setChecked(self.all_dates)
            allbox.toggled.connect(self.set_all)
            v.addWidget(allbox)
            js = [j for j in x["journals"] if self.all_dates or ps <= j["date"] <= pe]
            v.addWidget(table(["Date", "Debit", "Credit", "Amount", "Description"], [(j["date"], j["dr"], j["cr"], f"{j['amount']:,.2f}", j["text"]) for j in js],
                              right=(3,), height=False))
            return w

        def attach(self):
            if attach_contracts(self, self.lid):
                self.win.refresh_all()

        def contracts(self):
            w = QWidget()
            v = QVBoxLayout(w)
            self.con = contract_list(load(), self.lid)
            v.addLayout(row_of(button("Add contract", self.attach, icon="SP_FileLinkIcon"), button("Open selected", self.open_selected_contract, "alt", icon="SP_FileIcon"),
                                button("Remove selected", self.remove_contract, "danger", icon="SP_TrashIcon"), button("Open contracts folder", open_contract_folder, "alt", icon="SP_DirIcon")))
            self.con_table = table(["File", "Added", "Size (KB)", "Present"], [(e["original"], e["added"].replace("T", " "), f"{e['size'] / 1024:,.0f}",
                                   "Yes" if contract_path(self.lid, e).is_file() else "Missing") for e in self.con], right=(2,), height=False)
            v.addWidget(self.con_table if self.con else label("No contract copies yet. Use Add contract."))
            v.addWidget(label(f"Copies are kept in the contracts folder next to the app ({contracts_dir()}). A removed contract is moved to contracts/_deleted, not erased.", "muted"))
            return w

        def selected_contract(self):
            r = self.con_table.currentRow() if self.con else -1
            if not 0 <= r < len(self.con):
                show_info(self, "Select a contract in the list first.")
                return None
            return self.con[r]

        def open_selected_contract(self):
            e = self.selected_contract()
            if e:
                path = contract_path(self.lid, e)
                open_path(path) if path.is_file() else show_error(self, "The contract copy is missing from the contracts folder.")

        def remove_contract(self):
            e = self.selected_contract()
            if e and confirm(self, f"Remove {e['original']} from {self.lid}?\n\nThe copy is moved to contracts/_deleted, so you can still recover it."):
                keep = self.tabs.currentIndex()
                remove_contract(self.lid, e["file"])
                self.refresh()
                self.tabs.setCurrentIndex(keep)

        def set_all(self, on):
            self.all_dates = on
            keep = self.tabs.currentIndex()
            self.refresh()
            self.tabs.setCurrentIndex(keep)

        def export(self, kind):
            data, res, ps, pe = computed()
            l = find_lease(data, self.lid)
            safe = "".join(ch for ch in self.lid if ch.isalnum() or ch in "-_") or "lease"
            with Busy():
                if kind == "pdf":
                    one = [x for x in res if x["lease"]["id"] == self.lid]
                    draft = not all(ok for _, ok, _ in pre_checks(res, ps, pe, date.today())[0])
                    f = export_pdf(one, data["settings"], data.get("logo"), draft=draft, remarks=True, single=True,
                                   sections=["disclosures", "movements", "maturity"])
                else:
                    wanted = {self.lid, l["head_lease"]}
                    f = export_excel([x for x in res if x["lease"]["id"] in wanted], data["settings"], data.get("logo"))
            log("Export", f"Lease {self.lid} {'PDF' if kind == 'pdf' else 'Excel'}")
            save_file(self, f, f"Lease_{safe}_{pe}.{kind}", "PDF (*.pdf)" if kind == "pdf" else "Excel workbook (*.xlsx)")

    # ---- Disclosures
    class Disclosures(Page):
        title = "Disclosures and movements"

        def refresh(self):
            self.reset()
            data, res, ps, pe = computed()
            rep = report(res, ps, pe)
            cur, prv = f"{rep['pe']:%d %b %Y}", f"{rep['ppe']:%d %b %Y}"
            self.lay.addLayout(row_of(button("Change period", lambda: self.win.go("Settings"), "alt"),
                                      button("Excel", lambda: self.win.reports.excel(), "alt"), button("PDF", lambda: self.win.reports.pdf_all(), "alt")))
            tabs = QTabWidget()
            tabs.setMinimumHeight(560)
            # summary
            w = QWidget()
            v = QVBoxLayout(w)
            rows, last = [], None
            for s_, l_, a, b in rep["lines"]:
                if s_ != last:
                    rows.append((s_.upper(), "", ""))
                    last = s_
                rows.append(("   " + l_, money(a), money(b)))
            v.addWidget(label("Amounts recognised", "h2"))
            v.addWidget(table(["", f"Period to {cur}", f"Period to {prv}"], rows, right=(1, 2)))
            v.addWidget(label("Balances at period end", "h2"))
            brows = [(("      " if n.startswith("of which") else "") + n, money(rep["heads"][k]), money(rep["prior"][k])) for k, n in BALANCE_ROWS]
            brows.append(("Weighted average IBR on lease liabilities", f"{rep['heads']['wa_rate'] * 100:.2f}%", f"{rep['prior']['wa_rate'] * 100:.2f}%"))
            v.addWidget(table(["", cur, prv], brows, right=(1, 2)))
            if rep["by_class"]:
                crow = [(c, money(a), money(b), money(d), money(e)) for c, a, d, b, e in rep["by_class"]]
                crow.append(("Total", *[money(sum(r[i] for r in rep["by_class"])) for i in (1, 3, 2, 4)]))
                v.addWidget(label("Right-of-use assets by class", "h2"))
                v.addWidget(table(["Class", f"Carrying amount {cur}", f"Carrying amount {prv}", f"Depreciation to {cur}", f"Depreciation to {prv}"], crow, right=(1, 2, 3, 4)))
            v.addStretch(1)
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setWidget(w)
            tabs.addTab(sc, "Summary")
            # movements
            names = {x["lease"]["id"]: f"{x['lease']['property']} {x['lease']['unit']}".strip() for x in res}
            w = QWidget()
            v = QVBoxLayout(w)
            shown = False
            for now, before in zip(rep["movements"], rep["movements_prior"]):
                if not (now[4] or before[4]):
                    continue
                shown = True
                v.addWidget(label(now[0], "h2"))
                tree = QTreeWidget()
                tree.setColumnCount(len(now[3]) + 3)
                tree.setHeaderLabels(["Period", "Opening", *now[3], "Closing"])
                for lab, lines in ((f"To {cur}", now[4]), (f"To {prv}", before[4])):
                    tot = [sum(c) for c in zip(*(ln[1:] for ln in lines))] or [0] * (len(now[3]) + 2)
                    top = QTreeWidgetItem([lab, *[money(t) for t in tot]])
                    for ln in lines:
                        top.addChild(QTreeWidgetItem([f"{ln[0]}  {names.get(ln[0], '')}", *[money(t) for t in ln[1:]]]))
                    tree.addTopLevelItem(top)
                    for c in range(1, tree.columnCount()):
                        top.setTextAlignment(c, RIGHT)
                for c in range(tree.columnCount()):
                    tree.resizeColumnToContents(c)
                tree.setFixedHeight(130)
                v.addWidget(tree)
                v.addWidget(label("Select the arrow beside a period to see each lease.", "muted"))
            if not shown:
                v.addWidget(label("No movements in either period."))
            v.addStretch(1)
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setWidget(w)
            tabs.addTab(sc, "Movements")
            # maturity
            w = QWidget()
            v = QVBoxLayout(w)
            v.addWidget(label("Maturity analysis (undiscounted)", "h2"))
            mrows = []
            for k, n in MATURITY:
                mrows.append((n.upper(), *[""] * (len(BUCKETS) + 1)))
                for lab, due in ((f"At {cur}", rep["maturity"]), (f"At {prv}", rep["maturity_prior"])):
                    mrows.append(("   " + lab, *[money(t) for t in due[k]], money(sum(due[k]))))
            v.addWidget(table(["", *BUCKETS, "Total"], mrows, right=tuple(range(1, len(BUCKETS) + 2))))
            for title, recon in (("Lessee: payments to lease liabilities", LESSEE_RECON), ("Lessor: finance lease receipts to net investment", FINANCE_RECON)):
                v.addWidget(label(title, "h2"))
                v.addWidget(table(["", cur, prv], [(n, money(rep["heads"][k] * sg), money(rep["prior"][k] * sg)) for n, k, sg in recon], right=(1, 2)))
            v.addStretch(1)
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setWidget(w)
            tabs.addTab(sc, "Maturity")
            self.lay.addWidget(tabs)

    # ---- Reports and export
    class Reports(Page):
        title = "Reports and export"

        def __init__(self, win):
            super().__init__(win)
            self.sections = {}

        def refresh(self):
            self.reset()
            data, res, ps, pe = computed()
            st = data["settings"]
            checks, warnings = pre_checks(res, ps, pe, date.today())
            self.failed = not all(ok for _, ok, _ in checks)
            self.ps_edit, self.pe_edit = QLineEdit(st["period_start"]), QLineEdit(st["period_end"])
            presets = row_of(button("This year", lambda: self.preset("this"), "alt"), button("Last year", lambda: self.preset("last"), "alt"),
                             button("This quarter", lambda: self.preset("quarter"), "alt"))
            dates = row_of(QLabel("From"), self.ps_edit, QLabel("To"), self.pe_edit, button("Apply dates", self.apply_dates, "alt"))
            self.lay.addWidget(card(presets, dates, title="Reporting period"))
            rows = [(label_, "Pass" if ok else "FAIL: " + detail) for label_, ok, detail in checks]
            items = [table(["Check", "Result"], rows)]
            if self.failed:
                items.append(label("A check failed. You can still export, but the PDF is marked Draft.", "msg"))
            if warnings:
                items.append(label("\n".join(warnings), "msg"))
            self.lay.addWidget(card(*items, title="Checks before export"))
            sec = QHBoxLayout()
            self.sections = {}
            for k, n in PDF_SECTIONS:
                cb = QCheckBox(n)
                cb.setChecked(True)
                self.sections[k] = cb
                sec.addWidget(cb)
            self.remarks = QCheckBox("Remarks appendix")
            sec.addWidget(self.remarks)
            sec.addStretch(1)
            who = {"prepared": "", "reviewed": "", **data.get("signoff", {})}
            self.prepared, self.reviewed, self.signed = QLineEdit(who["prepared"]), QLineEdit(who["reviewed"]), QLineEdit(date.today().isoformat())
            sign = QHBoxLayout()
            for t, w in (("Prepared by", self.prepared), ("Reviewed by", self.reviewed), ("Sign-off date", self.signed)):
                sign.addWidget(QLabel(t))
                sign.addWidget(w)
            self.draft, self.final = QRadioButton("Draft"), QRadioButton("Final")
            self.draft.setChecked(True)
            self.final.setEnabled(not self.failed)
            stat = row_of(QLabel("Status"), self.draft, self.final)
            self.lay.addWidget(card(sec, sign, stat, row_of(button("Save PDF report", self.pdf)), title="PDF report"))
            self.lay.addWidget(card(label("Disclosures, register, movements, schedules with live formulas, cash flows and journals."),
                                    row_of(button("Save Excel workbook", self.excel)), title="Editable Excel workbook"))
            self.lay.addWidget(card(label("CSV file for the period. Account codes are optional (see Settings)."),
                                    row_of(button("By lease", lambda: self.journals("lease"), "alt"), button("Totalled by account", lambda: self.journals("account"), "alt")),
                                    title="Journals for your accounting system"))
            self.one = QComboBox()
            for x in res:
                self.one.addItem(f"{x['lease']['id']} {x['lease']['property']} {x['lease']['unit']}".strip(), x["lease"]["id"])
            self.lay.addWidget(card(self.one, row_of(button("Excel", lambda: self.single("xlsx"), "alt"), button("PDF", lambda: self.single("pdf"), "alt")),
                                    title="Single-lease report") if res else card(label("No leases yet."), title="Single-lease report"))
            self.done()

        def preset(self, name):
            a, b = preset_period(name, date.today())
            self.set_period(a, b)

        def apply_dates(self):
            try:
                self.set_period(pdate(self.ps_edit.text()), pdate(self.pe_edit.text()))
            except ValueError as e:
                show_error(self, str(e) if "period" in str(e) else "Enter both dates of the period.")

        def set_period(self, a, b):
            try:
                check_period(a, b)
            except ValueError as e:
                return show_error(self, str(e))
            data = load()
            data["settings"].update(period_start=a.isoformat(), period_end=b.isoformat())
            save(data)
            log("Settings", f"Period set to {a} to {b}")
            self.win.refresh_all()

        def pdf_all(self):
            data, res, ps, pe = computed()
            draft = not all(ok for _, ok, _ in pre_checks(res, ps, pe, date.today())[0])
            with Busy():
                f = export_pdf(res, data["settings"], data.get("logo"), draft=draft)
            log("Export", f"PDF report for {ps} to {pe}")
            save_file(self, f, f"IFRS16_{pe}{'_draft' if draft else ''}.pdf", "PDF (*.pdf)")

        def pdf(self):
            sections = [k for k, cb in self.sections.items() if cb.isChecked()]
            if not sections:
                return show_info(self, "Tick at least one section for the PDF.")
            data, res, ps, pe = computed()
            who = {"prepared": self.prepared.text().strip()[:80], "reviewed": self.reviewed.text().strip()[:80]}
            try:
                signed = f"{pdate(self.signed.text()):%d %b %Y}"
            except ValueError:
                signed = ""
            data["signoff"] = who
            save(data)
            failed = not all(ok for _, ok, _ in pre_checks(res, ps, pe, date.today())[0])
            draft = failed or not self.final.isChecked()
            with Busy():
                f = export_pdf(res, data["settings"], data.get("logo"), sections, self.remarks.isChecked(), {**who, "date": signed}, draft)
            log("Export", f"PDF report{' (Draft)' if draft else ''} for {ps} to {pe}")
            save_file(self, f, f"IFRS16_{pe}{'_draft' if draft else ''}.pdf", "PDF (*.pdf)")

        def excel(self):
            data, res, ps, pe = computed()
            with Busy():
                f = export_excel(res, data["settings"], data.get("logo"))
            log("Export", f"Excel workbook for {ps} to {pe}")
            save_file(self, f, f"IFRS16_{pe}.xlsx", "Excel workbook (*.xlsx)")

        def journals(self, by):
            data, res, ps, pe = computed()
            f = journals_csv(res, ps, pe, data.get("accounts", {}), by)
            log("Export", f"Journal file by {by} for {ps} to {pe}")
            save_file(self, f, f"Journals_by_{by}_{pe}.csv", "CSV (*.csv)")

        def single(self, kind):
            lid = self.one.currentData()
            if lid:
                self.win.detail.lid = lid
                self.win.detail.export(kind)

    # ---- Import
    class Importer(Page):
        title = "Import data"

        def __init__(self, win):
            super().__init__(win)
            self.path, self.result = None, None

        def refresh(self):
            self.reset()
            self.lay.addWidget(card(label("Fill in the Leases sheet. The Help sheet lists every column. Add a Changes sheet row for each change you want to load with the lease."),
                                    row_of(button("Save Excel template", lambda: self.template("xlsx"), "alt"), button("Save CSV template", lambda: self.template("csv"), "alt")),
                                    title="1. Get the template"))
            self.file_label = label("No file chosen.", "muted")
            self.add_only, self.update_mode, self.valid_only = QRadioButton("Add new leases only (leases already in the app are left untouched)"), \
                QRadioButton("Add new leases and update existing ones (same ID is overwritten, its change history is kept)"), \
                QCheckBox("If some rows have errors, import only the valid rows")
            self.update_mode.setChecked(True)
            self.lay.addWidget(card(label("Excel (.xlsx) or CSV file, up to 5 MB and 2,000 leases."), row_of(button("Choose file", self.choose, "alt"), self.file_label),
                                    self.update_mode, self.add_only, self.valid_only,
                                    label("Nothing is saved yet. You will see what the import would do, and a backup is saved before anything changes.", "muted"),
                                    row_of(button("Check the file", self.check)), title="2. Check your file"))
            self.out = QVBoxLayout()
            self.lay.addLayout(self.out)
            self.done()

        def template(self, kind):
            buf = template_xlsx() if kind == "xlsx" else template_csv()
            save_file(self, buf, f"lease_import_template.{kind}", "Excel workbook (*.xlsx)" if kind == "xlsx" else "CSV (*.csv)")

        def choose(self):
            path, _ = QFileDialog.getOpenFileName(self, "Choose a file to import", str(Path.home()), "Lease files (*.xlsx *.csv)")
            if path:
                self.path = path
                self.file_label.setText(path)
                clear_layout(self.out)

        def check(self, valid_only=None):
            if not self.path:
                return show_info(self, "Choose a file first.")
            try:
                raw = Path(self.path).read_bytes()
            except OSError:
                return show_error(self, "Nothing was imported. The file could not be opened.")
            valid = self.valid_only.isChecked() if valid_only is None else valid_only
            mode = "add" if self.add_only.isChecked() else "update"
            try:
                result = import_preview(raw, Path(self.path).name, load(), mode, valid)
            except ValueError as e:
                return show_error(self, f"Nothing was imported. {e}")
            except Exception:
                return show_error(self, "Nothing was imported. The file could not be read.")
            self.result, self.base, self.name, self.valid = result, lease_hash(load()), Path(self.path).name, valid
            c = result["counts"]
            log("Import", f"{self.name} checked: {c['new']} new, {c['update']} updates, {c['errors']} errors")
            clear_layout(self.out)
            line = f"{c['total']} rows: {c['new']} new, {c['update']} to update, {c['skipped']} skipped, {c['errors']} with errors"
            line += f"; {c['changes']} changes to add." if c["changes"] else "."
            items = [label(f"<b>{escape(self.name)}</b><br>{line}")]
            items += [label(n, "msg") for n in result["notices"]]
            if c["update"]:
                items.append(label(f"{c['update']} existing lease(s) will be overwritten with the values in this file. Their change history is kept.", "msg"))
            if c["errors"] and not valid:
                items.append(label("Nothing will be imported until every error is fixed. Fix the file and check it again, or import only the valid rows.", "msg"))
            elif c["errors"]:
                items.append(label("Rows with errors are left out. Only the valid rows will be imported.", "msg"))
            buttons = []
            if result["new"] is not None:
                n = c["new"] + c["update"]
                buttons.append(button(f"Import {n} lease{'s' if n != 1 else ''}" + (f" and {c['changes']} change(s)" if c["changes"] else ""), self.confirm_import))
            if c["errors"] and not valid and c["new"] + c["update"]:
                buttons.append(button("Check importing only the valid rows", lambda: self.check(True), "alt"))
            if buttons:
                items.append(row_of(*buttons))
            rows = [(r["n"], r["id"] or "(blank)", r["action"], "; ".join(r["detail"]), money(r["liab"]), money(r["rou"]), money(r["ni"])) for r in result["rows"]]
            items.append(table(["Row", "Lease", "Result", "Details", "Lease liability", "Right-of-use asset", "Net investment"], rows, right=(4, 5, 6), height=False))
            items.append(label(f"Balances are at {load()['settings']['period_end']}, calculated as the app would after the import.", "muted"))
            if result["changes"]:
                items.append(label("Changes", "h2"))
                items.append(table(["Row", "Lease", "Result", "Details"], [(c_["n"], c_["lease"] or "(blank)", c_["status"], c_["text"]) for c_ in result["changes"]], height=False))
            self.out.addWidget(card(*items, title="Check the import"))

        def confirm_import(self):
            data = load()
            if self.result["new"] is None:
                return show_info(self, "There is nothing to import.")
            if self.base != lease_hash(data):
                clear_layout(self.out)
                return show_error(self, "Your leases changed since the check. Check the file again so the import is checked against the latest data.")
            c = self.result["counts"]
            make_backup("Before import")
            save(self.result["new"])
            log("Import", f"{self.name}: {c['new']} added, {c['update']} updated, {c['changes']} changes")
            self.result = None
            show_info(self, f"Imported {c['new']} new and {c['update']} updated leases"
                            + (f" with {c['changes']} changes" if c["changes"] else "") + ". A backup was saved first.")
            self.win.refresh_all()
            self.win.go("Leases")

    # ---- Backup and log
    class Backup(Page):
        title = "Backup, recovery and log"

        def refresh(self):
            self.reset()
            backups = list_backups()
            manual = next((b for b in backups if b["kind"] != "auto"), None)
            note = f"Last backup you made: {manual['saved']} ({manual['leases']} leases)." if manual else "You have not made a backup yet."
            self.lay.addWidget(card(label("A backup is a copy of all your leases, changes, remarks, logo and settings. Keep one outside this computer."),
                                    row_of(button("Save backup file...", self.save_copy), button("Save a backup in the backups folder", self.quick, "alt")),
                                    label(f"{note} The app also saves one automatically before every delete, import and restore (the newest {KEEP_AUTO} are kept). "
                                          f"Contract files are not inside the backup file: also copy the contracts folder ({contracts_dir()}).", "muted"),
                                    title="Back up"))
            self.names = [b["name"] for b in backups]
            self.tab = table(["Saved", "Reason", "Type", "Leases"], [(b["saved"], b["reason"], BACKUP_KINDS[b["kind"]], b["leases"]) for b in backups], right=(3,), height=False)
            self.tab.setMinimumHeight(180)
            items = [self.tab if backups else label("No saved backups yet.")]
            items.append(row_of(button("Restore selected", self.restore_selected), button("Save a copy of selected...", self.copy_selected, "alt"),
                                button("Restore from a backup file...", self.from_file, "alt")))
            items.append(label("Restoring shows what is in the backup first. Your current data is saved before it is replaced, so a restore can be undone.", "muted"))
            self.lay.addWidget(card(*items, title="Recover"))
            rows = read_log(50)
            self.lay.addWidget(card(row_of(button("Save log file...", self.save_log, "alt")), table(["Time", "Action", "Detail"], rows, height=False) if rows else label("Nothing recorded yet."),
                                    label("Also saved as lease_manager.log next to the app. It records what happened and when, with lease IDs but no amounts. Showing the latest 50.", "muted"),
                                    title="Activity log"))
            self.done()

        def save_copy(self):
            body = json.dumps(envelope(current_data(), "Downloaded backup", "manual"), indent=1).encode("utf-8")
            if save_file(self, body, f"lease_manager_backup_{datetime.now():%Y%m%d-%H%M%S}.json", "Backup (*.json)"):
                log("Backup", "Backup file saved")
                self.win.refresh_all()

        def quick(self):
            name = make_backup("Manual backup", "manual")
            log("Backup", f"Manual backup saved as {name}")
            show_info(self, f"Backup saved in the backups folder as {name}.")
            self.win.refresh_all()

        def selected_name(self):
            r = self.tab.currentRow() if hasattr(self.tab, "currentRow") else -1
            return self.names[r] if 0 <= r < len(self.names) else None

        def copy_selected(self):
            name = self.selected_name()
            if not name:
                return show_info(self, "Select a backup in the list first.")
            save_file(self, (backup_dir() / name).read_bytes(), name, "Backup (*.json)")

        def save_log(self):
            f = log_file()
            save_file(self, f.read_bytes() if f.exists() else b"", "lease_manager.log", "Log (*.log *.txt)")

        def restore_selected(self):
            name = self.selected_name()
            if not name:
                return show_info(self, "Select a backup in the list first.")
            self.restore(name)

        def from_file(self):
            path, _ = QFileDialog.getOpenFileName(self, "Choose a backup file", str(Path.home()), "Backup (*.json)")
            if not path:
                return
            try:
                raw = Path(path).read_bytes()
                if len(raw) > 50 * 1024 * 1024:
                    raise ValueError("The file is larger than 50 MB.")
                env, data = check_backup(raw)
            except (ValueError, OSError) as e:
                return show_error(self, str(e) if isinstance(e, ValueError) else "The file could not be opened.")
            env["reason"], env["kind"] = f"Uploaded {Path(path).name}"[:120], "upload"
            name = write_backup(env, "upload")
            log("Backup", f"Backup file {Path(path).name} checked and kept")
            self.restore(name)

        def restore(self, name):
            if not BACKUP_NAME.match(name) or not (backup_dir() / name).is_file():
                return show_error(self, "That backup was not found.")
            try:
                env, data = check_backup((backup_dir() / name).read_bytes())
            except ValueError as e:
                return show_error(self, str(e))
            now = current_data()
            ids = ", ".join(l["id"] for l in data["leases"][:30]) + (" ..." if len(data["leases"]) > 30 else "")
            text, ok = QInputDialog.getText(self, "Restore a backup",
                                            f"Replace your data with this backup?\n\nSaved: {env['saved'].replace('T', ' ')[:16]}\nReason: {env['reason']}\n"
                                            f"Entity: {data['settings']['entity']}\nPeriod: {data['settings']['period_start']} to {data['settings']['period_end']}\n"
                                            f"Leases in the backup: {len(data['leases'])}: {ids}\nLeases now: {len(now['leases'])}\n\n"
                                            "Your current data is saved first, so you can restore it again.\nType RESTORE to confirm:")
            if not ok:
                return
            if text.strip() != "RESTORE":
                return show_info(self, "Type RESTORE to confirm.")
            safety = make_backup(f"Before restoring {name}")
            save(data)
            log("Restore", f"Restored {name} ({len(data['leases'])} leases); previous data saved as {safety}")
            show_info(self, f"Restored {len(data['leases'])} leases. Your previous data was saved as {safety}, so you can undo this.")
            self.win.refresh_all()
            self.win.go("Dashboard")

    # ---- Settings
    class Settings(Page):
        title = "Settings"

        def refresh(self):
            self.reset()
            data = load()
            st = data["settings"]
            self.fields = {k: QLineEdit(st[k]) for k in ("entity", "currency", "period_start", "period_end")}
            form = QFormLayout()
            for k, t in (("entity", "Entity name"), ("currency", "Currency"), ("period_start", "Period start (YYYY-MM-DD)"), ("period_end", "Period end (YYYY-MM-DD)")):
                form.addRow(t, self.fields[k])
            self.remove_logo = False
            self.new_logo = None
            self.logo_view = QLabel()
            self.show_logo(data.get("logo"))
            logo_row = row_of(button("Choose logo...", self.pick_logo, "alt"), button("Remove logo", self.drop_logo, "alt"))
            self.lay.addWidget(card(form, label("Company logo", "h2"), self.logo_view, logo_row,
                                    label("PNG or JPG, up to 2 MB. The logo appears in the menu, the PDF report and the Excel workbook.", "muted"),
                                    row_of(button("Save settings", self.save)), title="Entity and reporting period"))
            self.codes = {n: QLineEdit(data.get("accounts", {}).get(n, "")) for n in ACCOUNTS}
            g = QFormLayout()
            for n, w in self.codes.items():
                w.setMaxLength(30)
                g.addRow(n, w)
            self.lay.addWidget(card(g, row_of(button("Save account codes", self.save_codes)), title="Account codes for the journal file (optional)"))
            self.done()

        def show_logo(self, b64):
            if b64:
                pm = QPixmap()
                pm.loadFromData(base64.b64decode(b64))
                self.logo_view.setPixmap(pm.scaledToWidth(220) if pm.width() > 220 else pm)
            else:
                self.logo_view.setText("No logo.")

        def pick_logo(self):
            path, _ = QFileDialog.getOpenFileName(self, "Choose a logo", str(Path.home()), "Pictures (*.png *.jpg *.jpeg)")
            if path:
                try:
                    self.new_logo = read_logo(Path(path).read_bytes())
                except (ValueError, OSError) as e:
                    return show_error(self, str(e) if isinstance(e, ValueError) else "The file could not be opened.")
                self.remove_logo = False
                self.show_logo(self.new_logo)

        def drop_logo(self):
            self.remove_logo, self.new_logo = True, None
            self.logo_view.clear()
            self.logo_view.setText("No logo.")

        def save(self):
            data = load()
            try:
                s = {k: w.text().strip()[:100] for k, w in self.fields.items()}
                if not s["entity"] or not s["currency"]:
                    raise ValueError("Enter the entity name and currency.")
                check_period(pdate(s["period_start"]), pdate(s["period_end"]))
            except ValueError as e:
                return show_error(self, str(e))
            if self.new_logo:
                data["logo"] = self.new_logo
            elif self.remove_logo:
                data.pop("logo", None)
            data["settings"] = s
            save(data)
            log("Settings", f"Settings saved; period {s['period_start']} to {s['period_end']}")
            self.win.refresh_all()
            show_info(self, "Settings saved.")

        def save_codes(self):
            data = load()
            codes = {n: w.text().strip()[:30] for n, w in self.codes.items()}
            data["accounts"] = {n: v for n, v in codes.items() if v}
            save(data)
            log("Settings", "Account codes saved")
            show_info(self, "Account codes saved.")

    # ---- Main window
    class Window(QMainWindow):
        NAV = ["Dashboard", "Leases", "Disclosures", "Reports and export", "Import data", "Backup and log", "Settings"]

        def __init__(self):
            super().__init__()
            self.setWindowTitle("Lease Manager")
            self.resize(1360, 860)
            root = QWidget()
            self.setCentralWidget(root)
            lay = QHBoxLayout(root)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            nav = QFrame()
            nav.setObjectName("nav")
            nav.setFixedWidth(220)
            nl = QVBoxLayout(nav)
            self.logo = QLabel()
            self.logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
            nl.addWidget(self.logo)
            nl.addWidget(QLabel("Lease Manager"))
            self.list = QListWidget()
            self.list.setObjectName("navlist")
            self.list.addItems(self.NAV)
            nl.addWidget(self.list, 1)
            lay.addWidget(nav)
            right = QVBoxLayout()
            self.title = label("", "title")
            self.sub = label("", "muted")
            head = QVBoxLayout()
            head.setContentsMargins(24, 18, 24, 6)
            head.addWidget(self.title)
            head.addWidget(self.sub)
            right.addLayout(head)
            self.stack = QStackedWidget()
            right.addWidget(self.stack, 1)
            lay.addLayout(right, 1)
            self.dashboard, self.leases, self.disclosures, self.reports = Dashboard(self), Leases(self), Disclosures(self), Reports(self)
            self.importer, self.backup, self.settings, self.detail = Importer(self), Backup(self), Settings(self), Detail(self)
            self.pages = {"Dashboard": self.dashboard, "Leases": self.leases, "Disclosures": self.disclosures, "Reports and export": self.reports,
                          "Import data": self.importer, "Backup and log": self.backup, "Settings": self.settings, "Lease": self.detail}
            for p in self.pages.values():
                self.stack.addWidget(p)
            self.list.currentRowChanged.connect(lambda i: i >= 0 and self.show_page(self.NAV[i]))
            self.list.setCurrentRow(0)

        def show_page(self, name):
            page_ = self.pages[name]
            self.stack.setCurrentWidget(page_)
            self.refresh_header(name)
            try:
                page_.refresh()
            except (ValueError, KeyError, OverflowError, StopIteration) as e:
                show_error(self, f"This screen could not be built: {e}")

        def go(self, name):
            if name == "Lease":
                return self.show_page(name)
            row = self.NAV.index(name)
            if self.list.currentRow() == row:
                self.show_page(name)
            else:
                self.list.setCurrentRow(row)

        def refresh_header(self, name=None):
            data = load()
            st = data["settings"]
            name = name or self.NAV[self.list.currentRow()]
            self.title.setText(f"Lease {self.detail.lid}" if name == "Lease" else self.pages[name].title)
            self.sub.setText(f"{st['entity']} · {st['period_start']} to {st['period_end']} · {st['currency']}")
            b64 = data.get("logo")
            if b64:
                pm = QPixmap()
                pm.loadFromData(base64.b64decode(b64))
                self.logo.setPixmap(pm.scaledToWidth(150))
            else:
                self.logo.clear()

        def refresh_all(self):
            current = self.stack.currentWidget()
            self.refresh_header("Lease" if current is self.detail else None)
            current.refresh()

        def open_lease(self, lid):
            self.detail.show_lease(lid)
            self.stack.setCurrentWidget(self.detail)
            self.refresh_header("Lease")

        def add_lease(self):
            d = LeaseForm(self)
            if d.exec() and d.saved_id:
                self.open_lease(d.saved_id)

        def edit_lease(self, lid):
            old = find_lease(load(), lid)
            d = LeaseForm(self, old)
            if d.exec():
                self.open_lease(lid) if self.stack.currentWidget() is self.detail else self.refresh_all()

        def change_lease(self, lid):
            d = ChangeDialog(self, lid)
            if d.exec() and d.applied:
                self.open_lease(lid)

        def delete_lease(self, lid):
            data = load()
            ids = with_subleases(data, lid)
            text = f"Delete {len(ids)} lease{'s' if len(ids) > 1 else ''}: {', '.join(ids)}?\n\nIt cannot be undone from the app. A backup copy of your data is saved first."
            if len(ids) > 1:
                typed, ok = QInputDialog.getText(self, "Delete leases", text + f"\n\nThis also deletes the subleases below. Type the lease ID ({lid}) to confirm:")
                if not ok or typed.strip().upper() != lid.upper():
                    return show_info(self, "Nothing was deleted.") if ok else None
            elif not confirm(self, text):
                return
            make_backup(f"Before deleting {', '.join(ids)}")
            data["leases"] = [o for o in data["leases"] if o["id"] not in ids]
            retire_contracts(data, ids)
            save(data)
            log("Delete", f"{', '.join(ids)} deleted")
            show_info(self, f"Deleted {', '.join(ids)}. A backup was saved first (see Backup and log).")
            self.go("Leases")

    return QApplication, Window


def run_qt():
    try:
        QApplication, Window = build_qt()
    except ImportError:
        print('The desktop window needs PyQt6. Install it with:\n  "%s" -m pip install PyQt6\n'
              "Or run the browser version with: python lease_manager.py --web" % sys.executable)
        if sys.stdin and sys.stdin.isatty():
            input("Press Enter to close.")
        return 1
    qt = QApplication(sys.argv)
    qt.setStyle("Fusion")
    qt.setStyleSheet(STYLE)

    def crash(kind, value, trace):  # PyQt6 would otherwise close the whole window on an unexpected error
        import traceback
        text = "".join(traceback.format_exception(kind, value, trace))
        try:
            log("Error", text.strip().splitlines()[-1][:200])
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.critical(None, "Lease Manager", f"Something went wrong, but your data is safe.\n\n{value}\n\nDetails were written to the log.")
        except Exception:
            print(text)
    sys.excepthook = crash
    win = Window()
    win.show()
    return qt.exec()


def free_port():
    for port in range(5050, 5070):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise SystemExit("No free port between 5050 and 5069.")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(0 if selftest() else 1)
    if "--web" not in sys.argv:
        sys.exit(run_qt())
    if url_for is None:
        sys.exit('The browser version needs Flask:  "%s" -m pip install flask' % sys.executable)
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    print(f"Lease Manager is running. Open {url} if your browser does not open.")
    print("Keep this window open. Press Ctrl+C to stop.")
    threading.Timer(1.0, webbrowser.open, [url]).start()
    app.run(host="127.0.0.1", port=port, debug=False)
