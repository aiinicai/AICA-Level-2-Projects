#!/usr/bin/env python3
"""
tally_cashflow_sync.py  -  Tally payables -> Cashflow workbook sync
=====================================================================

What it does (one run = one sync):
  1. READ    posted vouchers from Tally (XML over HTTP) or from a CSV export.
  2. RECOGNISE  payables: supplier invoices, freelancer and admin bills booked to a creditor.
               Payment vouchers that settle a bill (Agst Ref) reduce / close it.
  3. CLASSIFY   each payable into the cashflow category (rules first, optional Claude fallback).
  4. DATE       due date = Tally bill credit period, else invoice date + 30 days.
               Overdue items are pulled into the current month. The due date picks the month column.
  5. WRITE      a 'Tally_Feed' sheet (one row per payable) into the cashflow workbook, plus
               'Tally_Exceptions', 'Tally_Summary' and 'Tally_Sync_Log' sheets.
  6. LINK       (first run only, then idempotent) adds SUMIFS to the Trade Payables, Freelancers and
               Admin Costs rows of each Unit (Categorywise) sheet, so the Consolidated cashflow
               updates by itself. Nothing else in the Assistant Manager's workbook is touched.

Tally is only ever READ. A timestamped backup of the workbook is taken before every write.

Usage examples:
    python tally_cashflow_sync.py --workbook Cashflow.xlsx --source tally
    python tally_cashflow_sync.py --workbook Cashflow.xlsx --source csv --csv tally_export.csv
    python tally_cashflow_sync.py --workbook Cashflow.xlsx --source tally --dry-run
"""
import argparse
import calendar
import copy
import csv
import datetime as dt
import json
import os
import re
import shutil
import sys
import time
import urllib.request
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# --------------------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------------------
CATEGORIES = ["Trade Payables", "Freelancers / Part timers", "Admin Costs"]
MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
FEED_SHEET, EXC_SHEET, SUM_SHEET, LOG_SHEET = "Tally_Feed", "Tally_Exceptions", "Tally_Summary", "Tally_Sync_Log"
FEED_LAST_ROW = 5000   # SUMIFS range depth on Tally_Feed
FIRST_MONTH_COL, LAST_MONTH_COL = 2, 25   # B..Y on the (Categorywise) sheets = Jan-26 .. Dec-27
FEED_COLS = ["Key", "Unit", "Tally Company", "Voucher Date", "Voucher Type", "Bill Ref / Voucher No",
             "Party / Vendor", "Cashflow Category", "Outstanding (OMR)", "Invoice Amount (OMR)",
             "Credit Days", "Credit Source", "Due Date", "Cashflow Month", "Status", "Overdue",
             "Classification Basis", "Narration", "Flags", "First Seen", "Sync Change"]
FC = {name: i + 1 for i, name in enumerate(FEED_COLS)}   # column number by name
NOTE_TEXT = ("Tally link: the Trade Payables, Freelancers / Part timers and Admin Costs rows of the three unit "
             "tabs now add a SUMIFS over the 'Tally_Feed' tab (written by tally_cashflow_sync.py from payables posted "
             "in Tally; Status = Open only; month = due-date month, overdue items in the sync month). The unit tabs' "
             "original formulas are unchanged and sit first in each cell. FY2027 cells that previously pointed to the "
             "preceding month now carry that month's original (pre-Tally) formula, so one-off Tally payables are not "
             "carried forward into later months' run-rate. See 'Tally_Exceptions' for items needing review, e.g. a "
             "vendor that is also keyed manually in the detailed tab (possible double count).")


# --------------------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------------------
def month_start(d):
    return dt.date(d.year, d.month, 1)


def add_months(d, n):
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return dt.date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def parse_ymd(s):
    return dt.datetime.strptime(s.strip(), "%Y%m%d").date()


def parse_credit_period(text, vdate):
    """Return (days:int|None, due:date|None). Understands '30 Days', '45', '2 Weeks', '1 Month', or a date."""
    if not text:
        return None, None
    t = text.strip()
    m = re.fullmatch(r"(\d+)\s*(days?|d)?", t, re.I)
    if m:
        return int(m.group(1)), None
    m = re.fullmatch(r"(\d+)\s*(weeks?|w)", t, re.I)
    if m:
        return int(m.group(1)) * 7, None
    m = re.fullmatch(r"(\d+)\s*(months?|m)", t, re.I)
    if m:
        due = add_months(vdate, int(m.group(1)))
        return (due - vdate).days, None
    for fmt in ("%d-%b-%Y", "%d-%b-%y", "%Y%m%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            due = dt.datetime.strptime(t, fmt).date()
            return (due - vdate).days, due
        except ValueError:
            pass
    return None, None


def month_label(d):
    return f"{MONTH_ABBR[d.month - 1]}-{str(d.year)[2:]}"


def header_to_month(text):
    m = re.fullmatch(r"([A-Za-z]{3})-(\d{2})", str(text).strip())
    if not m:
        raise ValueError(f"Unexpected month header: {text!r}")
    return dt.date(2000 + int(m.group(2)), MONTH_ABBR.index(m.group(1).title()) + 1, 1)


# --------------------------------------------------------------------------------------
# Step 1a - Read from Tally (XML over HTTP)
# --------------------------------------------------------------------------------------
def tally_post(url, xml_text, timeout):
    req = urllib.request.Request(url, data=xml_text.encode("utf-8"), method="POST",
                                 headers={"Content-Type": "text/xml; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16", errors="replace")
    else:
        text = raw.decode("utf-8", errors="replace")
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]|&#(?:[0-8]|11|12|1[4-9]|2[0-9]|3[01]);", "", text)  # Tally can emit control chars


def voucher_request(company, d_from, d_to):
    fetch = ("Date, VoucherTypeName, VoucherNumber, PartyLedgerName, Narration, IsCancelled, IsOptional, "
             "AllLedgerEntries.LedgerName, AllLedgerEntries.Amount, AllLedgerEntries.IsDeemedPositive, "
             "AllLedgerEntries.BillAllocations.Name, AllLedgerEntries.BillAllocations.BillType, "
             "AllLedgerEntries.BillAllocations.Amount, AllLedgerEntries.BillAllocations.BillCreditPeriod")
    return f"""<ENVELOPE>
 <HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE><ID>CashflowPayableVouchers</ID></HEADER>
 <BODY><DESC>
  <STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
   <SVCURRENTCOMPANY>{company}</SVCURRENTCOMPANY><SVFROMDATE>{d_from:%Y%m%d}</SVFROMDATE><SVTODATE>{d_to:%Y%m%d}</SVTODATE>
  </STATICVARIABLES>
  <TDL><TDLMESSAGE>
   <COLLECTION NAME="CashflowPayableVouchers" ISMODIFY="No"><TYPE>Voucher</TYPE><FETCH>{fetch}</FETCH></COLLECTION>
  </TDLMESSAGE></TDL>
 </DESC></BODY>
</ENVELOPE>"""


def _txt(el, tag, default=""):
    f = el.find(tag)
    return (f.text or "").strip() if f is not None and f.text else default


def parse_tally_xml(xml_text, company, cfg):
    """Tally XML -> list of normalised voucher dicts."""
    tax_kw = [k.lower() for k in cfg["tax_ledger_keywords"]]
    root = ET.fromstring(xml_text)
    err = root.find(".//LINEERROR")
    if err is not None:
        raise RuntimeError(f"Tally reported an error for '{company}': {err.text}")
    out = []
    for v in root.iter("VOUCHER"):
        vtype = _txt(v, "VOUCHERTYPENAME") or v.get("VCHTYPE", "")
        party = _txt(v, "PARTYLEDGERNAME")
        entries = list(v.iter("ALLLEDGERENTRIES.LIST")) + list(v.iter("LEDGERENTRIES.LIST"))  # name differs by release
        debit_ledgers, bills = [], []
        for e in entries:
            name = _txt(e, "LEDGERNAME")
            is_debit = _txt(e, "ISDEEMEDPOSITIVE").lower() == "yes"
            amount = abs(float(_txt(e, "AMOUNT", "0") or 0))
            if is_debit and not any(k in name.lower() for k in tax_kw) and name != party:
                debit_ledgers.append(name)
            e_bills = []
            for b in e.iter("BILLALLOCATIONS.LIST"):
                e_bills.append({"ledger": name, "ref": _txt(b, "NAME"), "type": _txt(b, "BILLTYPE"),
                                "side": "debit" if is_debit else "credit",
                                "amount": abs(float(_txt(b, "AMOUNT", "0") or 0)),
                                "credit_period": _txt(b, "BILLCREDITPERIOD")})
            if not e_bills and not is_debit and name == party and amount > 0:   # bill-by-bill off
                e_bills.append({"ledger": name, "ref": _txt(v, "VOUCHERNUMBER"), "type": "New Ref",
                                "side": "credit", "amount": amount, "credit_period": ""})
            bills.extend(e_bills)
        out.append({"company": company, "date": parse_ymd(_txt(v, "DATE")), "vtype": vtype,
                    "vno": _txt(v, "VOUCHERNUMBER"), "party": party, "narration": _txt(v, "NARRATION"),
                    "cancelled": _txt(v, "ISCANCELLED").lower() == "yes",
                    "optional": _txt(v, "ISOPTIONAL").lower() == "yes",
                    "debit_ledgers": debit_ledgers, "bills": bills})
    return out


def read_from_tally(cfg, as_of):
    d_from, d_to = as_of - dt.timedelta(days=cfg["lookback_days"]), as_of
    vouchers, failures = [], []
    for company in cfg["companies"]:
        try:
            xml_text = tally_post(cfg["tally"]["url"], voucher_request(company, d_from, d_to),
                                  cfg["tally"]["timeout_seconds"])
            vouchers += parse_tally_xml(xml_text, company, cfg)
        except Exception as ex:  # noqa: BLE001 - we want to report every failure type
            failures.append(f"{company}: {ex}")
    return vouchers, failures


# --------------------------------------------------------------------------------------
# Step 1b - Read from a CSV export (fallback when Tally's HTTP port is not available)
# --------------------------------------------------------------------------------------
CSV_HEADERS = ["Company", "Date", "VoucherType", "VoucherNo", "Party", "ExpenseLedger", "Narration",
               "BillRef", "BillType", "Side", "Amount", "CreditPeriod", "Cancelled"]


def read_from_csv(path, cfg):
    """One row per bill allocation. Date as YYYYMMDD. Side = credit|debit. See 3_Example_Files/tally_export_example.csv"""
    grouped = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            k = (row["Company"], row["VoucherType"], row["VoucherNo"])
            v = grouped.setdefault(k, {"company": row["Company"], "date": parse_ymd(row["Date"]),
                                       "vtype": row["VoucherType"], "vno": row["VoucherNo"], "party": row["Party"],
                                       "narration": row["Narration"], "optional": False,
                                       "cancelled": row.get("Cancelled", "").strip().lower() in ("yes", "y", "true", "1"),
                                       "debit_ledgers": [], "bills": []})
            if row["ExpenseLedger"] and row["ExpenseLedger"] not in v["debit_ledgers"]:
                v["debit_ledgers"].append(row["ExpenseLedger"])
            if row["BillRef"]:
                v["bills"].append({"ledger": row["Party"], "ref": row["BillRef"], "type": row["BillType"],
                                   "side": row["Side"].strip().lower(), "amount": abs(float(row["Amount"])),
                                   "credit_period": row["CreditPeriod"]})
    return list(grouped.values())


# --------------------------------------------------------------------------------------
# Step 3 - Classification (rules first, optional Claude fallback)
# --------------------------------------------------------------------------------------
def classify_by_rules(voucher, cfg):
    rules = cfg["category_rules"]
    order = ["Freelancers / Part timers", "Admin Costs", "Trade Payables"]   # most specific first
    sources = [("expense ledger", " ".join(voucher["debit_ledgers"]).lower()),
               ("narration", voucher["narration"].lower()),
               ("party name", voucher["party"].lower())]
    for src_name, text in sources:
        if not text:
            continue
        for cat in order:
            for kw in rules.get(cat, []):
                if kw in text:
                    return cat, f"Rule: {src_name} contains '{kw}'"
    return None, None


def ai_classify(voucher, party, cfg):
    """Optional: ask Claude for items the rules cannot classify. Returns (category, basis) or (None, None)."""
    ai = cfg.get("ai", {})
    try:
        import anthropic  # type: ignore
    except ImportError:
        return None, None
    if not os.getenv("ANTHROPIC_API_KEY"):
        return None, None
    prompt_path = Path(__file__).parent / ai["prompt_file"]
    system = prompt_path.read_text(encoding="utf-8")
    payload = {"voucher_type": voucher["vtype"], "expense_ledgers": voucher["debit_ledgers"],
               "narration": voucher["narration"]}
    if ai.get("send_party_name"):
        payload["party"] = party
    try:
        client = anthropic.Anthropic()
        resp = client.messages.create(model=ai["model"], max_tokens=300, system=system,
                                      messages=[{"role": "user", "content": json.dumps(payload)}])
        data = json.loads(re.search(r"\{.*\}", resp.content[0].text, re.S).group(0))
        if data.get("category") in CATEGORIES and float(data.get("confidence", 0)) >= 0.7:
            return data["category"], f"AI: {data.get('reason', '')[:80]} (conf {float(data['confidence']):.2f})"
    except Exception:  # noqa: BLE001 - AI is best-effort; fall back to default
        pass
    return None, None


# --------------------------------------------------------------------------------------
# Steps 2 + 4 - Recognise payables, settle, date them
# --------------------------------------------------------------------------------------
def build_feed(vouchers, cfg, as_of, use_ai=False, ai_fn=None):
    creating = set(cfg["payable_creating_voucher_types"])
    horizon_first = dt.datetime.strptime(cfg["model_horizon"]["first_month"], "%Y-%m").date()
    horizon_last = dt.datetime.strptime(cfg["model_horizon"]["last_month"], "%Y-%m").date()
    dec = cfg["currency_decimals"]
    rows, exceptions = {}, []
    settled = defaultdict(float)
    dup_index = {}

    def exc(sev, row, issue, action):
        exceptions.append({"Severity": sev, "Unit": row["Unit"], "Ref": row["Ref"], "Party": row["Party"],
                           "Issue": issue, "Action": action})

    for v in sorted(vouchers, key=lambda x: (x["date"], x["vno"])):
        if v["cancelled"] or v["optional"]:
            continue
        unit = cfg["companies"][v["company"]]
        for b in v["bills"]:
            key = (v["company"], b["ledger"], b["ref"])
            if b["side"] == "credit" and b["type"] == "New Ref" and v["vtype"] in creating:
                if key in rows:
                    continue
                cat, basis = classify_by_rules(v, cfg)
                if cat is None and use_ai:
                    cat, basis = (ai_fn or ai_classify)(v, b["ledger"], cfg)
                flags = []
                if cat is None:
                    cat, basis = cfg["default_category"], "Default: no rule matched"
                    if v["vtype"] != "Purchase":
                        flags.append("CATEGORY DEFAULTED")
                days, due_from_tally = parse_credit_period(b["credit_period"], v["date"])
                credit_source = "Tally" if days is not None else "Default"
                days = days if days is not None else cfg["default_credit_days"]
                due = due_from_tally or (v["date"] + dt.timedelta(days=days))
                overdue = due < as_of
                bucket = month_start(as_of if overdue else due)
                rows[key] = {"Key": "|".join(key), "Unit": unit, "Tally Company": v["company"],
                             "Voucher Date": v["date"], "Voucher Type": v["vtype"], "Ref": b["ref"],
                             "Party": b["ledger"], "Category": cat, "Invoice": round(b["amount"], dec),
                             "Credit Days": days, "Credit Source": credit_source, "Due Date": due,
                             "Month": bucket, "Overdue": "Yes" if overdue else "No", "Basis": basis,
                             "Narration": v["narration"], "flags": flags, "settled": 0.0}
                dk = (v["company"], b["ledger"], round(b["amount"], dec), v["date"])
                if dk in dup_index:
                    flags.append("POSSIBLE DUPLICATE")
                else:
                    dup_index[dk] = b["ref"]
            elif b["side"] == "debit" and b["type"] == "Agst Ref":
                settled[key] += b["amount"]

    out_rows = []
    for key, r in rows.items():
        r["settled"] = round(settled.get(key, 0.0), dec)
        outstanding = round(r["Invoice"] - r["settled"], dec)
        r["Outstanding"] = max(outstanding, 0.0)
        r["Status"] = "Settled" if outstanding <= 0.0005 else "Open"
        if 0 < r["settled"] < r["Invoice"] - 0.0005:
            r["flags"].append("PART-PAID")
        if r["settled"] > r["Invoice"] + 0.0005:
            r["flags"].append("OVER-SETTLED")
        if r["Overdue"] == "Yes" and r["Status"] == "Open":
            r["flags"].append("OVERDUE")
        if r["Voucher Date"] > as_of:
            r["flags"].append("FUTURE-DATED")
        if r["Status"] == "Open" and not (horizon_first <= r["Month"] <= horizon_last):
            r["flags"].append("OUTSIDE MODEL HORIZON")
        if r["Invoice"] <= 0:
            r["flags"].append("NON-POSITIVE AMOUNT")
        out_rows.append(r)

    # exceptions (only for items that still matter: Open, or the flag concerns data quality)
    for r in out_rows:
        f = r["flags"]
        if "OUTSIDE MODEL HORIZON" in f:
            exc("High", r, f"Due month {month_label(r['Month'])} is outside the cashflow model "
                f"({month_label(horizon_first)} to {month_label(horizon_last)}); amount {r['Outstanding']:,.3f} is NOT in any column.",
                "Extend the model or confirm payment terms with the vendor.")
        if "NON-POSITIVE AMOUNT" in f:
            exc("High", r, "Zero or negative invoice amount.", "Check the voucher in Tally.")
        if "CATEGORY DEFAULTED" in f:
            exc("Medium", r, f"No rule matched; booked under {r['Category']} by default (ledger/narration not recognised).",
                "Confirm the category, then add a keyword to category_rules in config.json.")
        if "POSSIBLE DUPLICATE" in f and r["Status"] == "Open":
            exc("Medium", r, "Same party, amount and date as another voucher.", "Confirm it is not a duplicate entry in Tally.")
        if "OVERDUE" in f:
            late = (as_of - r["Due Date"]).days
            exc("Medium", r, f"Overdue by {late} days (due {r['Due Date']:%d-%b-%Y}); shown in {month_label(r['Month'])}.",
                "Confirm payment timing with the Finance Manager.")
        if "FUTURE-DATED" in f:
            exc("Medium", r, f"Voucher dated {r['Voucher Date']:%d-%b-%Y}, after the sync date.", "Check the voucher date.")
        if "OVER-SETTLED" in f:
            exc("Medium", r, "Payments exceed the invoice amount.", "Check payment vouchers (advance or wrong reference?).")
        if "PART-PAID" in f:
            exc("Info", r, f"Part-paid: {r['settled']:,.3f} paid, {r['Outstanding']:,.3f} still outstanding.", "None; outstanding balance is in the cashflow.")
    return out_rows, exceptions


# --------------------------------------------------------------------------------------
# Step 5/6 - Workbook update
# --------------------------------------------------------------------------------------
HDR_FILL = PatternFill("solid", fgColor="1F3864")
HDR_FONT = Font(bold=True, color="FFFFFF")
FILL_OVERDUE = PatternFill("solid", fgColor="FFF2CC")
FILL_SETTLED = PatternFill("solid", fgColor="E7E6E6")
FILL_SEV = {"High": PatternFill("solid", fgColor="F8CBAD"), "Medium": PatternFill("solid", fgColor="FFF2CC"),
            "Info": PatternFill("solid", fgColor="DDEBF7")}


def _fresh_sheet(wb, name, index=None):
    if name in wb.sheetnames:
        del wb[name]
    return wb.create_sheet(name, index) if index is not None else wb.create_sheet(name)


def _header(ws, headers, row=1):
    for i, h in enumerate(headers, 1):
        c = ws.cell(row, i, h)
        c.fill, c.font = HDR_FILL, HDR_FONT
        c.alignment = Alignment(wrap_text=True, vertical="center")


def read_previous_feed(wb):
    prev = {}
    if FEED_SHEET not in wb.sheetnames:
        return prev
    ws = wb[FEED_SHEET]
    for r in range(2, ws.max_row + 1):
        key = ws.cell(r, FC["Key"]).value
        if key:
            prev[key] = {"amount": ws.cell(r, FC["Outstanding (OMR)"]).value, "month": ws.cell(r, FC["Cashflow Month"]).value,
                         "status": ws.cell(r, FC["Status"]).value, "first_seen": ws.cell(r, FC["First Seen"]).value}
    return prev


def manual_forecast_names(wb, cfg):
    """Vendor names the Assistant Manager already keys by hand in each '(detailed)' tab (for double-count check)."""
    found = defaultdict(dict)
    for unit in set(cfg["companies"].values()):
        name = f"{unit} (detailed)"
        if name not in wb.sheetnames:
            continue
        ws = wb[name]
        for r in range(1, ws.max_row + 1):
            if ws.cell(r, 2).value in CATEGORIES and ws.cell(r, 1).value:
                found[unit][str(ws.cell(r, 1).value).strip().lower()] = r
    return found


def write_feed(wb, rows, prev, now):
    ws = _fresh_sheet(wb, FEED_SHEET)
    _header(ws, FEED_COLS)
    stats = {"new": 0, "changed": 0, "unchanged": 0}
    for i, r in enumerate(sorted(rows, key=lambda x: (x["Unit"], x["Month"], x["Party"], x["Ref"])), start=2):
        p = prev.get(r["Key"])
        month_dt = dt.datetime.combine(r["Month"], dt.time())
        if p is None:
            change = "New"
        elif (p["status"] != r["Status"] or abs(float(p["amount"] or 0) - r["Outstanding"]) > 0.0005
              or (p["month"] and p["month"].date() != r["Month"])):
            change = "Changed"
        else:
            change = "Unchanged"
        stats[change.lower()] += 1
        vals = {"Key": r["Key"], "Unit": r["Unit"], "Tally Company": r["Tally Company"],
                "Voucher Date": r["Voucher Date"], "Voucher Type": r["Voucher Type"], "Bill Ref / Voucher No": r["Ref"],
                "Party / Vendor": r["Party"], "Cashflow Category": r["Category"], "Outstanding (OMR)": r["Outstanding"],
                "Invoice Amount (OMR)": r["Invoice"], "Credit Days": r["Credit Days"], "Credit Source": r["Credit Source"],
                "Due Date": r["Due Date"], "Cashflow Month": month_dt, "Status": r["Status"], "Overdue": r["Overdue"],
                "Classification Basis": r["Basis"], "Narration": r["Narration"], "Flags": "; ".join(r["flags"]),
                "First Seen": (p["first_seen"] if p and p["first_seen"] else now), "Sync Change": change}
        for name, val in vals.items():
            c = ws.cell(i, FC[name], val)
            if name in ("Voucher Date", "Due Date"):
                c.number_format = "dd-mmm-yyyy"
            elif name == "Cashflow Month":
                c.number_format = "mmm-yy"
            elif name in ("Outstanding (OMR)", "Invoice Amount (OMR)"):
                c.number_format = "#,##0.000"
            elif name == "First Seen":
                c.number_format = "dd-mmm-yyyy hh:mm"
        fill = FILL_SETTLED if r["Status"] == "Settled" else (FILL_OVERDUE if r["Overdue"] == "Yes" else None)
        if fill:
            for col in range(1, len(FEED_COLS) + 1):
                ws.cell(i, col).fill = fill
    widths = [34, 8, 16, 13, 11, 16, 28, 24, 15, 15, 9, 10, 13, 11, 9, 8, 38, 30, 28, 17, 11]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(FEED_COLS))}{max(2, len(rows) + 1)}"
    ws.row_dimensions[1].height = 32
    return stats


def write_exceptions(wb, exceptions):
    ws = _fresh_sheet(wb, EXC_SHEET)
    _header(ws, ["Severity", "Unit", "Bill Ref / Voucher No", "Party", "Issue", "Action required"])
    order = {"High": 0, "Medium": 1, "Info": 2}
    for i, e in enumerate(sorted(exceptions, key=lambda x: (order[x["Severity"]], x["Unit"], x["Ref"])), start=2):
        for j, k in enumerate(["Severity", "Unit", "Ref", "Party", "Issue", "Action"], 1):
            c = ws.cell(i, j, e[k])
            c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(i, 1).fill = FILL_SEV[e["Severity"]]
    for i, w in enumerate([10, 8, 18, 28, 80, 55], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"


def _sumifs(unit, cat, month):
    rng = lambda col: f"{FEED_SHEET}!${col}$2:${col}${FEED_LAST_ROW}"  # noqa: E731
    return (f'SUMIFS({rng("I")},{rng("B")},"{unit}",{rng("H")},"{cat}",'
            f'{rng("N")},DATE({month.year},{month.month},1),{rng("O")},"Open")')


def write_summary(wb, as_of):
    ws = _fresh_sheet(wb, SUM_SHEET)
    ws["A1"] = "Tally payables feeding the cashflow - by unit, category and due month (OMR, Status = Open)"
    ws["A1"].font = Font(bold=True, size=12)
    ws["A2"] = f"Source: {FEED_SHEET} tab. Sync date {as_of:%d-%b-%Y}. All figures are live formulas."
    months = [dt.date(2026 + (i // 12), i % 12 + 1, 1) for i in range(24)]
    row = 4
    unit_total_rows = []
    for unit in ["Unit A", "Unit B", "Unit C"]:
        _header(ws, [unit], row)
        for j, m in enumerate(months):
            c = ws.cell(row, 2 + j, dt.datetime.combine(m, dt.time()))
            c.number_format = "mmm-yy"
            c.fill, c.font = HDR_FILL, HDR_FONT
        c = ws.cell(row, 2 + len(months), "Total")
        c.fill, c.font = HDR_FILL, HDR_FONT
        first = row + 1
        for k, cat in enumerate(CATEGORIES):
            r = first + k
            ws.cell(r, 1, cat)
            for j, m in enumerate(months):
                c = ws.cell(r, 2 + j, "=" + _sumifs(unit, cat, m))
                c.number_format = "#,##0.000;-#,##0.000;-"
            tc = ws.cell(r, 2 + len(months), f"=SUM(B{r}:{get_column_letter(1 + len(months))}{r})")
            tc.number_format = "#,##0.000"
        tr = first + len(CATEGORIES)
        ws.cell(tr, 1, f"Total {unit}").font = Font(bold=True)
        for j in range(len(months) + 1):
            col = get_column_letter(2 + j)
            c = ws.cell(tr, 2 + j, f"=SUM({col}{first}:{col}{tr - 1})")
            c.number_format = "#,##0.000;-#,##0.000;-"
            c.font = Font(bold=True)
        unit_total_rows.append(tr)
        row = tr + 2
    total_col = get_column_letter(2 + len(months))
    ws.cell(row, 1, "Total Open payables in Tally_Feed (all months)").font = Font(bold=True)
    c = ws.cell(row, 2, f'=SUMIFS({FEED_SHEET}!$I$2:$I${FEED_LAST_ROW},{FEED_SHEET}!$O$2:$O${FEED_LAST_ROW},"Open")')
    c.number_format = "#,##0.000"
    ws.cell(row + 1, 1, "Total placed in cashflow months above").font = Font(bold=True)
    c = ws.cell(row + 1, 2, "=" + "+".join(f"{total_col}{r}" for r in unit_total_rows))
    c.number_format = "#,##0.000"
    ws.cell(row + 2, 1, "Difference (must be 0.000; otherwise an item is outside the model or in an unmapped category)").font = Font(bold=True)
    c = ws.cell(row + 2, 2, f"=ROUND(B{row}-B{row + 1},3)")
    c.number_format = "#,##0.000"
    ws.cell(row + 2, 3, f'=IF(B{row + 2}=0,"OK","CHECK - see Tally_Exceptions")').font = Font(bold=True)
    ws.column_dimensions["A"].width = 44
    for j in range(2, 3 + len(months)):
        ws.column_dimensions[get_column_letter(j)].width = 12
    ws.freeze_panes = "B4"


def link_workbook(wb, cfg):
    """Idempotently add the SUMIFS link to the three category rows of each unit tab. Returns number of cells changed."""
    ptr = re.compile(r"^=\$?([A-Z]{1,3})\$?(\d+)$")
    changed = 0
    for unit in sorted(set(cfg["companies"].values())):
        sheet_name = f"{unit} (Categorywise)"
        if sheet_name not in wb.sheetnames:
            raise KeyError(f"Workbook has no sheet '{sheet_name}'")
        ws = wb[sheet_name]
        months = {}
        for col in range(FIRST_MONTH_COL, LAST_MONTH_COL + 1):
            months[col] = header_to_month(ws.cell(5, col).value)
        expected = [dt.date(2026 + (i // 12), i % 12 + 1, 1) for i in range(24)]
        if [months[c] for c in range(FIRST_MONTH_COL, LAST_MONTH_COL + 1)] != expected:
            raise ValueError(f"{sheet_name}: month headers are not Jan-26..Dec-27 in columns B..Y")
        rows = {}
        for r in range(6, 56):
            label = ws.cell(r, 1).value
            if isinstance(label, str) and label.strip() in CATEGORIES and label.strip() not in rows:
                rows[label.strip()] = r
        for cat in CATEGORIES:
            if cat not in rows:
                raise KeyError(f"{sheet_name}: category row '{cat}' not found")
            r = rows[cat]
            orig = {c: ws.cell(r, c).value for c in range(FIRST_MONTH_COL, LAST_MONTH_COL + 1)}
            if any(isinstance(v, str) and FEED_SHEET in v for v in orig.values()):
                continue   # already linked

            def resolve(col, depth=0):
                v = orig[col]
                m = ptr.match(v) if isinstance(v, str) else None
                if m and int(m.group(2)) == r and depth < 30:
                    tgt = openpyxl.utils.column_index_from_string(m.group(1))
                    if FIRST_MONTH_COL <= tgt < col:
                        return resolve(tgt, depth + 1)
                return v

            for col in range(FIRST_MONTH_COL, LAST_MONTH_COL + 1):
                base = resolve(col)
                if isinstance(base, str) and base.startswith("="):
                    expr = base[1:]
                elif isinstance(base, (int, float)):
                    expr = repr(base)
                elif base is None:
                    expr = "0"
                else:
                    raise ValueError(f"{sheet_name}!{get_column_letter(col)}{r}: unexpected text value {base!r}")
                ws.cell(r, col).value = f"={expr}+{_sumifs(unit, cat, months[col])}"
                changed += 1
    for name in [f"{u} (Categorywise)" for u in sorted(set(cfg['companies'].values()))] + ["Consolidated (Categorywise)"]:
        ws = wb[name]
        if any(isinstance(ws.cell(r, 1).value, str) and "Tally link:" in ws.cell(r, 1).value
               for r in range(50, ws.max_row + 1)):
            continue
        last = max(r for r in range(1, ws.max_row + 1) if ws.cell(r, 1).value is not None)
        src = ws.cell(last, 1)
        n_notes = sum(1 for r in range(50, last + 1) if re.match(r"^\d+\.", str(ws.cell(r, 1).value or "")))
        c = ws.cell(last + 1, 1, f"{n_notes + 1}. {NOTE_TEXT}")
        c.font, c.alignment = copy.copy(src.font), copy.copy(src.alignment)
    return changed


def write_log(wb, entry):
    if LOG_SHEET not in wb.sheetnames:
        ws = wb.create_sheet(LOG_SHEET)
        _header(ws, list(entry.keys()))
        for i in range(1, len(entry) + 1):
            ws.column_dimensions[get_column_letter(i)].width = 17
        ws.freeze_panes = "A2"
    ws = wb[LOG_SHEET]
    r = ws.max_row + 1
    for j, v in enumerate(entry.values(), 1):
        c = ws.cell(r, j, v)
        if isinstance(v, float):
            c.number_format = "#,##0.000"
        if isinstance(v, dt.datetime):
            c.number_format = "dd-mmm-yyyy hh:mm"


# --------------------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------------------
def load_config(path):
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    return cfg


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sync payables from Tally into the cashflow workbook.")
    ap.add_argument("--workbook", required=True, help="Cashflow .xlsx to update")
    ap.add_argument("--output", help="Write to this file instead of updating the workbook in place")
    ap.add_argument("--config", default=str(Path(__file__).with_name("config.json")))
    ap.add_argument("--source", choices=["tally", "csv"], default="tally")
    ap.add_argument("--csv", help="CSV export (when --source csv)")
    ap.add_argument("--tally-url", help="Override the Tally URL in config.json")
    ap.add_argument("--as-of", help="Sync date YYYY-MM-DD (default: today)")
    ap.add_argument("--ai-classify", action="store_true", help="Use Claude for items the rules cannot classify")
    ap.add_argument("--allow-partial", action="store_true", help="Continue even if one company cannot be read")
    ap.add_argument("--dry-run", action="store_true", help="Read and report only; do not write the workbook")
    ap.add_argument("--backup-dir", default="backups")
    args = ap.parse_args(argv)

    t0 = time.time()
    cfg = load_config(args.config)
    if args.tally_url:
        cfg["tally"]["url"] = args.tally_url
    as_of = dt.date.fromisoformat(args.as_of) if args.as_of else dt.date.today()

    # 1. READ
    failures = []
    if args.source == "tally":
        vouchers, failures = read_from_tally(cfg, as_of)
    else:
        if not args.csv:
            ap.error("--csv is required with --source csv")
        vouchers = read_from_csv(args.csv, cfg)
    unknown = sorted({v["company"] for v in vouchers if v["company"] not in cfg["companies"]})
    if unknown:
        failures.append(f"Companies in the data but not in config.json: {unknown}")
        vouchers = [v for v in vouchers if v["company"] in cfg["companies"]]
    if failures and not args.allow_partial:
        print("SYNC STOPPED - workbook not changed, so no company's payables are silently dropped:")
        for f in failures:
            print("  -", f)
        print("Fix the issue or re-run with --allow-partial.")
        return 2

    # 2-4. RECOGNISE / CLASSIFY / DATE
    rows, exceptions = build_feed(vouchers, cfg, as_of, use_ai=args.ai_classify)

    # open workbook (needed for double-count check and previous-feed comparison)
    wb_path = Path(args.workbook)
    wb = openpyxl.load_workbook(wb_path)
    manual = manual_forecast_names(wb, cfg)
    for r in rows:
        nm = r["Party"].strip().lower()
        hit = next((row for name, row in manual.get(r["Unit"], {}).items()
                    if name == nm or name.startswith(nm + " ")), None)
        if hit and r["Status"] == "Open":
            r["flags"].append("ALSO IN MANUAL FORECAST")
            exceptions.append({"Severity": "Medium", "Unit": r["Unit"], "Ref": r["Ref"], "Party": r["Party"],
                               "Issue": f"Vendor also appears in '{r['Unit']} (detailed)' row {hit}; the same payable may be counted twice.",
                               "Action": "Assistant Manager to remove the manual entry for this invoice, or confirm it is a different payable."})
    for f in failures:
        exceptions.append({"Severity": "High", "Unit": "-", "Ref": "-", "Party": "-", "Issue": f, "Action": "Investigate before relying on the cashflow."})

    now = dt.datetime.now().replace(microsecond=0)
    prev = read_previous_feed(wb)
    current_keys = {r["Key"] for r in rows}
    removed = [k for k in prev if k not in current_keys]
    for k in removed:
        exceptions.append({"Severity": "Medium", "Unit": "-", "Ref": k.split("|")[-1], "Party": k.split("|")[1] if "|" in k else "-",
                           "Issue": "Synced earlier but no longer returned by Tally (deleted, altered or outside the look-back window).",
                           "Action": "Confirm in Tally; the item has been dropped from the cashflow."})

    open_rows = [r for r in rows if r["Status"] == "Open"]
    total_open = round(sum(r["Outstanding"] for r in open_rows), cfg["currency_decimals"])
    sev = defaultdict(int)
    for e in exceptions:
        sev[e["Severity"]] += 1

    print(f"Sync date {as_of} | source {args.source} | vouchers read {len(vouchers)}")
    print(f"Payable items {len(rows)} | open {len(open_rows)} | settled {len(rows) - len(open_rows)} | open total OMR {total_open:,.3f}")
    print(f"Exceptions: High {sev['High']}, Medium {sev['Medium']}, Info {sev['Info']}")
    if args.dry_run:
        print("Dry run - workbook not written.")
        return 0

    # 5-6. WRITE + LINK
    backup = "-"
    out_path = Path(args.output) if args.output else wb_path
    if not args.output:
        Path(args.backup_dir).mkdir(exist_ok=True)
        backup = str(Path(args.backup_dir) / f"{wb_path.stem}_{now:%Y%m%d_%H%M%S}{wb_path.suffix}")
        shutil.copy2(wb_path, backup)
    stats = write_feed(wb, rows, prev, now)
    write_exceptions(wb, exceptions)
    link_changed = link_workbook(wb, cfg)
    write_summary(wb, as_of)
    write_log(wb, {"Run time": now, "Sync date": dt.datetime.combine(as_of, dt.time()), "Source": args.source,
                   "Vouchers read": len(vouchers), "Payable items": len(rows), "Open items": len(open_rows),
                   "New": stats["new"], "Changed": stats["changed"], "Settled": len(rows) - len(open_rows),
                   "Removed": len(removed), "High": sev["High"], "Medium": sev["Medium"], "Info": sev["Info"],
                   "Open payables OMR": float(total_open), "Backup": backup, "Seconds": round(time.time() - t0, 1)})
    order = [s for s in wb.sheetnames if s not in (FEED_SHEET, EXC_SHEET, SUM_SHEET, LOG_SHEET)] + \
            [SUM_SHEET, FEED_SHEET, EXC_SHEET, LOG_SHEET]
    wb._sheets = [wb[s] for s in order]
    wb.calculation.fullCalcOnLoad = True    # Excel recalculates all formulas on open
    try:
        wb.save(out_path)
    except PermissionError:
        print(f"Cannot save {out_path}: the file is open in Excel. Close it (or use --output) and re-run.")
        return 3
    print(f"New {stats['new']} | changed {stats['changed']} | unchanged {stats['unchanged']} | removed {len(removed)}")
    if link_changed:
        print(f"First-time link: {link_changed} cells in the unit tabs now include the Tally feed.")
    print(f"Saved {out_path}" + (f" (backup: {backup})" if backup != "-" else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
