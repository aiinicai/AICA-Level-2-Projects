"""MSME Form I checks: table arithmetic, PANs, columns, reasons, period; optional ageing of the vendor ledger."""
from __future__ import annotations

import re
from datetime import date

import pandas as pd

from core.fees import estimate
from core.findings import CheckResult
from core.normalise import fmt_date, fmt_inr, parse_date, similarity
from core.tabular import find_col

from .parser import NUM_COLS, parse

PAN_RX = re.compile(r"^[A-Z]{3}[ABCFGHLJPTK][A-Z]\d{4}[A-Z]$")
COL_LABEL = {"treds_amt": "(d)(i) Paid within 45 days via TReDS", "other_amt": "(d)(ii) Paid within 45 days - other modes",
             "after45_amt": "(e) Paid after 45 days", "out_le45_amt": "(f) Outstanding 45 days or less",
             "out_gt45_amt": "(g) Outstanding more than 45 days"}
MSMED_DAYS = 45


def run(form_src, docs=None, settings=None) -> CheckResult:
    docs = {k: v for k, v in (docs or {}).items() if v is not None}
    settings = settings or {}
    f = parse(form_src)
    r = CheckResult("MSME-1", company=f["company_name"], cin=f["cin"], srn=f["srn"], fields=f)
    _period(r, f, settings)
    _table(r, f)
    if "vendors" in docs:
        _ledger(r, f, docs["vendors"])
    else:
        r.add("Supplier figures vs vendor ledger", "Not checked",
              remark="Upload the MSE vendor ledger (Excel / CSV) to age each invoice and verify every row.")
    if "previous" in docs:
        d = docs["previous"]
        r.documents.append({"key": "previous", "name": d.name, "label": "Previous MSME-1", "pages": len(d.pages),
                            "ocr_pages": d.scanned_pages, "review_pages": d.review_pages})
        prev_pans = set(re.findall(r"[A-Z]{5}\d{4}[A-Z]", d.text.replace("\n", "")))
        now = {s["pan"] for s in f["suppliers"] if s["out_gt45_amt"] or s["out_le45_amt"]}
        dropped = sorted(prev_pans - {s["pan"] for s in f["suppliers"]})
        if dropped:
            r.add("Suppliers in previous return not in this return", "Info", f"{len(dropped)} supplier(s)",
                  ", ".join(dropped[:8]), source=d.name,
                  remark="Confirm their earlier outstanding dues were paid (and reported as paid after 45 days if so).")
    return r


def _period(r, f, settings):
    fr, to = f["_from"], f["_to"]
    ok = fr and to and (fr.month, fr.day, to.month, to.day) in ((4, 1, 9, 30), (10, 1, 3, 31))
    r.add("Return period is a half-year (Apr-Sep / Oct-Mar)", "Pass" if ok else "Error",
          f"{f['period_from']} to {f['period_to']}", "01/04 - 30/09 or 01/10 - 31/03", reference="Field 2(b)")
    est = estimate("MSME-1", to, f["_filing_date"] or settings.get("check_date"))
    r.fee = est
    if est.due_date:
        late = est.status == "delayed"
        basis = "SRN filing date" if f["_filing_date"] else "today's date"
        r.add("Filed by the due date (31 Oct / 30 Apr)", "Warning" if late else "Pass", f"Half-year ended {f['period_to']}",
              f"Due {fmt_date(est.due_date)}; {basis} {fmt_date(est.filing_date)}" + (f" - {est.delay_days} day(s) late" if late else ""),
              source="rules/fees.yaml", reference="MCA Order 22.01.2019", method="Calculation")


def _table(r, f):
    rows = f["suppliers"]
    if not rows:
        r.add("Supplier table read", "Error", "No supplier rows found", reference="Item 3")
        return
    r.add("Supplier rows read", "Info", f"{len(rows)} supplier(s)", reference="Item 3")
    # totals
    tot = f["totals"]
    if tot:
        for k in NUM_COLS:
            s = sum(x[k] or 0 for x in rows)
            if tot.get(k) is not None and abs(s - tot[k]) > 0.5:
                lab = COL_LABEL.get(k, k.replace("_", " "))
                r.add(f"Total row: {lab}", "Error", fmt_inr(tot[k]) if k.endswith("amt") else f"{tot[k]:g}",
                      f"Sum of rows {fmt_inr(s) if k.endswith('amt') else f'{s:g}'}", reference="Item 3 - Total",
                      method="Calculation")
        if not any(r_.check.startswith("Total row") for r_ in r.findings):
            r.add("Total row equals sum of supplier rows", "Pass", "All 10 columns", "Recomputed", method="Calculation",
                  reference="Item 3 - Total")
    # PAN
    bad = [f"{x['sno']}. {x['name'][:25]} ({x['pan']})" for x in rows if not PAN_RX.match(x["pan"])]
    r.add("Supplier PAN format", "Error" if bad else "Pass", f"{len(rows) - len(bad)} of {len(rows)} valid",
          "; ".join(bad[:6]) or "AAAAA9999A", reference="Column (c)")
    seen = {}
    for x in rows:
        seen.setdefault(x["pan"], []).append(x["sno"])
    dup = {p: s for p, s in seen.items() if len(s) > 1}
    if dup:
        r.add("Same PAN reported more than once", "Warning", "; ".join(f"{p}: rows {s}" for p, s in dup.items()),
              reference="Column (c)", remark="Combine the supplier's dues into one row unless separate units are intended.")
    # number vs amount columns
    pairs = [("treds_no", "treds_amt"), ("other_no", "other_amt"), ("after45_no", "after45_amt"),
             ("out_le45_no", "out_le45_amt"), ("out_gt45_no", "out_gt45_amt")]
    wrong_col, no_count = [], 0
    for x in rows:
        for n, a in pairs:
            cnt = x[n] or 0
            if cnt > 1000 or (cnt > 0 and not (x[a] or 0)):
                wrong_col.append(f"Row {x['sno']} {x['name'][:22]}: No. = {cnt:g}, amount = {fmt_inr(x[a] or 0)} "
                                 f"({COL_LABEL[a]})")
            if (x[a] or 0) > 0 and not cnt:
                no_count += 1
    if wrong_col:
        r.add("'No.' column holds an amount instead of the number of transactions", "Error", "; ".join(wrong_col[:4]),
              "'No.' = number of transactions, 0 to 1000 (Instruction Kit, item 3)", reference="Columns (d)-(g)",
              remark="The amount appears to have been keyed into the No. column. Correct the row and the Total row.")
    if no_count:
        r.add("'No.' (number of transactions) left as 0 where an amount is reported", "Warning", f"{no_count} cell(s)",
              "Enter the number of transactions for each amount (Instruction Kit, item 3)", reference="Columns (d)-(g)")
    # reasons for delay
    missing = [f"{x['sno']}. {x['name'][:22]}" for x in rows
               if ((x["after45_amt"] or 0) > 0 or (x["out_gt45_amt"] or 0) > 0) and x["reason"] in ("", "0", "-")]
    if missing:
        r.add("Reason for delay given where dues exceed 45 days", "Error", "; ".join(missing[:6]), "Column (h) blank / 0",
              reference="Column (h)")
    else:
        r.add("Reason for delay given where dues exceed 45 days", "Pass", "All rows with late payment / overdue", "Given",
              reference="Column (h)")
    nothing = [str(x["sno"]) for x in rows if not any((x[k] or 0) for k in ("after45_amt", "out_le45_amt", "out_gt45_amt"))
               and not any((x[n] or 0) for n, _ in pairs)]
    if nothing:
        r.add("Suppliers with only payments within 45 days", "Info", f"Rows {', '.join(nothing[:15])}" + (" ..." if len(nothing) > 15 else ""),
              "Nothing overdue or paid late", reference="Item 3",
              remark="The return is for dues beyond 45 days; listing on-time payments is optional.")
    late_total = sum((x["after45_amt"] or 0) + (x["out_gt45_amt"] or 0) for x in rows)
    if late_total:
        r.add("Amount paid late or outstanding beyond 45 days", "Info", fmt_inr(late_total), "Interest under Sec 16 MSMED Act",
              reference="Sec 16, 23 MSMED Act",
              remark="Compound interest at 3x the RBI bank rate is payable and is not deductible under Sec 23; "
                     "check the disclosure in the financial statements and Form 3CD.")


def _ledger(r, f, doc):
    """Age each invoice in the uploaded ledger as at period end and compare per supplier."""
    df: pd.DataFrame = doc.sheet_with(("pan",), ("date",), ("amount", "value")).copy()
    r.documents.append({"key": "vendors", "name": doc.name, "label": "Vendor ledger", "pages": 1, "ocr_pages": 0,
                        "review_pages": []})
    c_pan, c_name = find_col(df, "pan"), find_col(df, "supplier", "vendor", "party", "name")
    c_inv = find_col(df, "acceptance", "invoice date", "bill date", "inv date", "date of invoice")
    c_amt = find_col(df, "amount", "value")
    c_pay = find_col(df, "payment date", "paid on", "date of payment")
    c_udy = find_col(df, "udyam")
    if not (c_pan and c_inv and c_amt):
        r.add("Vendor ledger columns", "Not checked", doc.name, "Need columns for PAN, invoice/acceptance date and amount",
              source=doc.name)
        return
    start, end = f["_from"], f["_to"]
    buckets = {}
    for _, row in df.iterrows():
        pan = str(row[c_pan]).strip().upper()
        inv = _d(row[c_inv])
        pay = _d(row[c_pay]) if c_pay else None
        try:
            amt = float(str(row[c_amt]).replace(",", ""))
        except ValueError:
            continue
        if not inv:
            continue
        b = buckets.setdefault(pan, {"name": str(row[c_name]) if c_name else "", "within": 0.0, "after45": 0.0,
                                     "out_le45": 0.0, "out_gt45": 0.0})
        if pay and start <= pay <= end:
            b["within" if (pay - inv).days <= MSMED_DAYS else "after45"] += amt
        elif pay is None or pay > end:
            b["out_le45" if (end - inv).days <= MSMED_DAYS else "out_gt45"] += amt
    form = {x["pan"]: x for x in f["suppliers"]}
    mism, missing = [], []
    for pan, b in buckets.items():
        x = form.get(pan)
        if x is None:
            if b["after45"] or b["out_gt45"]:
                missing.append(f"{b['name'][:28]} ({pan}): {fmt_inr(b['after45'] + b['out_gt45'])} late / overdue")
            continue
        for key, col in (("after45", "after45_amt"), ("out_le45", "out_le45_amt"), ("out_gt45", "out_gt45_amt")):
            if abs(b[key] - (x[col] or 0)) > 1:
                mism.append(f"Row {x['sno']} {x['name'][:20]} - {COL_LABEL[col]}: form {fmt_inr(x[col] or 0)}, ledger {fmt_inr(b[key])}")
        within_form = (x["treds_amt"] or 0) + (x["other_amt"] or 0)
        if abs(b["within"] - within_form) > 1:
            mism.append(f"Row {x['sno']} {x['name'][:20]} - paid within 45 days: form {fmt_inr(within_form)}, ledger {fmt_inr(b['within'])}")
    r.add("Supplier-wise amounts vs ageing of vendor ledger", "Error" if mism else "Pass",
          f"{len(form)} supplier(s) in form", "; ".join(mism[:5]) + (f" (+{len(mism) - 5} more)" if len(mism) > 5 else "") or "All buckets agree",
          source=doc.name, method="Calculation", reference="Columns (d)-(g)",
          remark=f"Ageing uses {MSMED_DAYS} days from invoice / acceptance date (Sec 15 MSMED Act) as at {fmt_date(end)}.")
    if missing:
        r.add("MSE suppliers in ledger with late / overdue dues missing from the form", "Error", "; ".join(missing[:5]),
              source=doc.name, method="Calculation", reference="Item 3")
    extra = [f"{x['sno']}. {x['name'][:22]}" for p, x in form.items() if p not in buckets]
    if extra:
        r.add("Suppliers in form not found in ledger", "Warning", "; ".join(extra[:6]), source=doc.name,
              remark="Check the PAN in the ledger or whether the supplier is registered as an MSE.")
    if c_udy:
        bad = [str(u) for u in df[c_udy].dropna().astype(str).unique() if not re.fullmatch(r"UDYAM-[A-Z]{2}-\d{2}-\d{7}", u.strip().upper())]
        r.add("Udyam registration numbers in ledger", "Warning" if bad else "Pass",
              f"{df[c_udy].notna().sum()} with Udyam no.", "; ".join(bad[:5]) or "Format UDYAM-XX-00-0000000",
              source=doc.name, remark="Only Micro and Small enterprises are reported; medium enterprises are excluded."
              if not bad else "Invalid format - verify on udyamregistration.gov.in.")


def _d(v) -> date | None:
    if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() in ("", "NaT", "nan", "None"):
        return None
    if hasattr(v, "date"):
        try:
            return v.date()
        except Exception:
            pass
    return parse_date(str(v))
