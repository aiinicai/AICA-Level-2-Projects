"""
GST Reconciliation MVP
Developed for Kolwalkar Galaxy Hospital – Medical Store
FY 2025-26

Requirements:
    pip install pandas openpyxl

Features:
- Select any number of Tally ledger Excel files and one GSTR-8A Excel file
- Automatic column detection with exception-based review (no manual mapping)
- Global voucher deduplication across Books ledgers
- Invoice matching on supplier GSTIN + normalized invoice number
- Categorizes Matched – Agree, Value Tax Differences, Books Not in 8A,
  Portal Not in Books, Manual Review, Duplicate Voucher Audit, Duplicate 8A
- Exports audit-ready workbook with review decision dropdowns and summary
- Preserves raw imported rows in workbook

Important:
- Data is processed locally on the user's PC.
- Review/eligibility conclusions are not automatically inferred.
"""

import os
import re
import math
import streamlit as st
from io import BytesIO
from datetime import datetime
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import CellIsRule

APP_TITLE = "GST Reconciliation MVP"
FY_LABEL = ""
DECISIONS = ["Accept as Reconciled", "Reject"]

# Standard internal fields used by reconciliation
FIELDS = [
    "Voucher No", "Voucher Date", "Supplier GSTIN", "Supplier Name",
    "Invoice No", "Invoice Date", "Taxable Value", "IGST", "CGST", "SGST", "Cess"
]
NUMERIC_FIELDS = ["Taxable Value", "IGST", "CGST", "SGST", "Cess"]


def clean_text(value):
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def normalize_gstin(value):
    return re.sub(r"\s+", "", clean_text(value)).upper()


def normalize_invoice(value):
    s = clean_text(value).upper()
    # Normalize insignificant whitespace and common separators only.
    s = re.sub(r"\s+", "", s)
    return s


def to_number(value):
    if pd.isna(value) or clean_text(value) == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = clean_text(value).replace(",", "").replace("₹", "")
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        return float(s)
    except Exception:
        return 0.0


def standardize_df(df, mapping, source_name):
    out = pd.DataFrame()
    for field in FIELDS:
        col = mapping.get(field)
        # Use object dtype to avoid pandas StringDtype rejecting numeric Excel cells
        # (e.g. voucher number 1379) in mixed-type source columns.
        out[field] = pd.Series(df[col].to_numpy(dtype=object), index=df.index, dtype=object) if col and col in df.columns else pd.Series([""] * len(df), index=df.index, dtype=object)
    out["Source File"] = source_name
    out["Source Row"] = range(2, len(out) + 2)
    for col in NUMERIC_FIELDS:
        out[col] = out[col].apply(to_number)
    out["Supplier GSTIN"] = out["Supplier GSTIN"].apply(normalize_gstin)
    out["Invoice No Original"] = out["Invoice No"].apply(clean_text)
    out["Invoice Key"] = out["Invoice No"].apply(normalize_invoice)
    out["Voucher No"] = out["Voucher No"].apply(clean_text)
    out["Supplier Name"] = out["Supplier Name"].apply(clean_text)
    return out


def first_nonblank(series):
    for x in series:
        if clean_text(x):
            return x
    return ""


def unique_voucher_books(books):
    """Deduplicate vouchers; exclude blank-Particulars Journal transfer rows from totals but audit them."""
    books = books.copy()
    blank_particulars_journal = (
        books.get("Supplier Name", pd.Series("", index=books.index)).map(clean_text).eq("")
        & books.get("Voucher Type", pd.Series("", index=books.index)).map(clean_text).str.casefold().eq("journal")
    )
    excluded = books.loc[blank_particulars_journal].copy()
    excluded["Audit Status"] = "Excluded from reconciliation: blank Particulars Journal transfer"
    excluded["Retained Voucher Occurrence"] = ""
    eligible = books.loc[~blank_particulars_journal].copy()
    eligible["_blank_voucher"] = eligible["Voucher No"].apply(lambda x: not bool(clean_text(x)))
    eligible["_dedup_key"] = eligible.apply(
        lambda r: f"BLANK::{r['Source File']}::{r['Source Row']}"
        if r["_blank_voucher"] else clean_text(r["Voucher No"]).upper(), axis=1)
    duplicate_mask = eligible.duplicated("_dedup_key", keep="first")
    dup = eligible.loc[duplicate_mask].copy()
    dup["Audit Status"] = "Repeated voucher occurrence across source ledgers"
    retained_source = eligible.loc[~duplicate_mask].set_index("_dedup_key")["Source File"].to_dict()
    dup["Retained Voucher Occurrence"] = dup["_dedup_key"].map(retained_source)
    retained = eligible.loc[~duplicate_mask].copy()
    retained.loc[retained["_blank_voucher"], "Deduplication Status"] = "Blank voucher – retained separately; review"
    retained.loc[~retained["_blank_voucher"], "Deduplication Status"] = "Unique voucher retained"
    audit_cols = list(dict.fromkeys(list(dup.columns) + list(excluded.columns)))
    audit = pd.concat([dup, excluded], ignore_index=True).reindex(columns=audit_cols)
    return (retained.drop(columns=["_blank_voucher", "_dedup_key"], errors="ignore"),
            audit.drop(columns=["_blank_voucher", "_dedup_key"], errors="ignore"))


def aggregate_portal_duplicates(portal):
    p = portal.copy()
    p["_key"] = p["Supplier GSTIN"].astype(str) + "|" + p["Invoice Key"].astype(str)
    duplicate_mask = p.duplicated("_key", keep=False) & (p["Invoice Key"] != "")
    dups = p.loc[duplicate_mask].copy()
    dups["Duplicate 8A Status"] = "Duplicate supplier GSTIN + invoice key"
    # Portal dataset remains intact; duplicate group is treated as manual review.
    return p, dups


def compare_amounts(book_row, portal_row, tolerance):
    comparisons = {}
    for f in NUMERIC_FIELDS:
        b = to_number(book_row.get(f, 0))
        p = to_number(portal_row.get(f, 0))
        comparisons[f + " Difference"] = round(b - p, 2)
    max_diff = max(abs(comparisons[f + " Difference"]) for f in NUMERIC_FIELDS)
    return comparisons, max_diff <= tolerance, max_diff


def reconcile(books, portal, tolerance, matching_mode="Macro-aligned: Invoice No + supplier corroboration"):
    """Macro-benchmarked, one-to-one reconciliation with indexed matching phases."""
    from difflib import SequenceMatcher

    books = books.copy().reset_index(drop=True)
    portal = portal.copy().reset_index(drop=True)
    for frame in (books, portal):
        for col in ["Supplier GSTIN", "Supplier Name", "Invoice Key", "Invoice No"]:
            if col in frame.columns:
                frame[col] = frame[col].map(clean_text).astype(object)
    books["Recon Status"] = ""
    portal["Recon Status"] = ""
    books["Matched Portal Source File"] = ""
    books["Matched Portal Source Row"] = ""

    def norm_name(value):
        s = clean_text(value).upper()
        s = re.sub(r"\b(M/S|MS|MESSRS)\b", " ", s)
        s = re.sub(r"\b(PRIVATE|PVT|LIMITED|LTD|LLP|COMPANY|CO)\b", " ", s)
        return re.sub(r"[^A-Z0-9]", "", s)

    def name_sim(a, b):
        na, nb = norm_name(a), norm_name(b)
        return 0.0 if not na or not nb else SequenceMatcher(None, na, nb).ratio() * 100

    def inv_key(row):
        return normalize_invoice(row.get("Invoice Key", row.get("Invoice No", "")))

    def invoice_sim(a, b):
        na, nb = normalize_invoice(a), normalize_invoice(b)
        return 0.0 if not na or not nb else SequenceMatcher(None, na, nb).ratio() * 100

    def date_norm(v):
        dt = pd.to_datetime(v, errors="coerce", dayfirst=True)
        return "" if pd.isna(dt) else dt.strftime("%Y-%m-%d")

    def supplier_supported(brow, prow, exact_invoice=False):
        bg, pg = normalize_gstin(brow.get("Supplier GSTIN", "")), normalize_gstin(prow.get("Supplier GSTIN", ""))
        ns = name_sim(brow.get("Supplier Name", ""), prow.get("Supplier Name", ""))
        if matching_mode == "Strict: GSTIN + Invoice No":
            if not bg or not pg:
                return False, ns, "GSTIN missing under strict matching mode"
            return (bg == pg), ns, ("GSTIN exact" if bg == pg else "GSTIN mismatch")
        if matching_mode == "Invoice No + Supplier Name (GSTIN fallback)":
            threshold = 85 if exact_invoice else 88
            if ns >= threshold:
                return True, ns, "supplier name corroboration"
            return (bool(bg and pg and bg == pg)), ns, ("GSTIN exact" if bg and pg and bg == pg else "supplier name weak")
        if bg and pg:
            return (bg == pg or ns >= 93), ns, ("GSTIN exact" if bg == pg else "GSTIN mismatch; strong name corroboration")
        threshold = 85 if exact_invoice else 88
        return ns >= threshold, ns, ("supplier name corroboration" if ns >= threshold else "supplier name weak")

    def tax_bucket(v):
        return int(math.floor(to_number(v)))

    # Portal indexes: exact invoice key and date/taxable buckets for efficient matching.
    portal_by_inv = {}
    portal_by_date_tax = {}
    portal_dates = []
    for pidx, prow in portal.iterrows():
        key = inv_key(prow)
        if key:
            portal_by_inv.setdefault(key, []).append(pidx)
        d = date_norm(prow.get("Invoice Date", prow.get("Voucher Date", "")))
        t = tax_bucket(prow.get("Taxable Value", 0))
        if d:
            portal_by_date_tax.setdefault((d, t), []).append(pidx)
        portal_dates.append(d)

    matched_agree, value_diffs, manual_review = [], [], []
    books_not, portal_not = [], []
    used_portal, used_books = set(), set()
    match_pairs = []

    # Phase 1: exact normalized invoice number/voucher key.
    for bidx, brow in books.iterrows():
        key = inv_key(brow)
        if not key:
            continue
        candidates = []
        for pidx in portal_by_inv.get(key, []):
            if pidx in used_portal:
                continue
            prow = portal.loc[pidx]
            supported, ns, basis = supplier_supported(brow, prow, exact_invoice=True)
            if supported:
                candidates.append((pidx, ns, basis))
        if len(candidates) == 1:
            pidx, ns, basis = candidates[0]
            match_pairs.append((bidx, pidx, "Exact normalized invoice key; " + basis, ns, 100.0))
            used_books.add(bidx)
            used_portal.add(pidx)
        elif len(candidates) > 1:
            rec = brow.to_dict()
            rec["Recon Category"] = "Manual Review"
            rec["Review Reason"] = "Multiple GSTR-8A candidates share invoice key and supplier corroboration"
            rec["Candidate Portal Rows"] = ", ".join(str(x[0]+1) for x in candidates)
            manual_review.append(rec)
            used_books.add(bidx)

    # Phase 2: fuzzy invoice/name matching, but only on same invoice date and
    # taxable value < Rs.1 difference. Indexed bins prevent quadratic scans.
    fuzzy_candidates = []
    for bidx, brow in books.iterrows():
        if bidx in used_books:
            continue
        binv = inv_key(brow)
        bdate = date_norm(brow.get("Invoice Date", brow.get("Voucher Date", "")))
        if not binv or not bdate:
            continue
        btax = tax_bucket(brow.get("Taxable Value", 0))
        candidate_ids = set()
        for tb in (btax-1, btax, btax+1):
            candidate_ids.update(portal_by_date_tax.get((bdate, tb), []))
        for pidx in candidate_ids:
            if pidx in used_portal:
                continue
            prow = portal.loc[pidx]
            ins = invoice_sim(binv, inv_key(prow))
            supported, ns, basis = supplier_supported(brow, prow, exact_invoice=False)
            taxdiff = abs(to_number(brow.get("Taxable Value", 0))-to_number(prow.get("Taxable Value", 0)))
            if ins >= 88 and supported and taxdiff < 1.0:
                fuzzy_candidates.append((ins+ns, bidx, pidx, ns, ins, basis))

    for score, bidx, pidx, ns, ins, basis in sorted(fuzzy_candidates, reverse=True):
        if bidx in used_books or pidx in used_portal:
            continue
        match_pairs.append((bidx, pidx, "Fuzzy invoice/name + exact date + taxable value; " + basis, ns, ins))
        used_books.add(bidx)
        used_portal.add(pidx)

    for bidx, pidx, basis, ns, ins in match_pairs:
        brow, prow = books.loc[bidx], portal.loc[pidx]
        diffs, agrees, max_diff = compare_amounts(brow, prow, tolerance)
        combined = {**brow.to_dict(), **{f"8A {k}": v for k, v in prow.to_dict().items()}}
        combined.update(diffs)
        combined["Maximum Absolute Difference"] = round(max_diff, 2)
        combined["Tolerance"] = tolerance
        combined["Match Basis"] = basis
        combined["Supplier Name Similarity %"] = round(ns, 2)
        combined["Invoice Number Similarity %"] = round(ins, 2)
        combined["Portal Source File"] = clean_text(prow.get("Source File", ""))
        combined["Portal Source Row"] = clean_text(prow.get("Source Row", ""))
        combined["Recon Category"] = "Matched – Agree" if agrees else "Value Tax Differences"
        combined["Review Reason"] = "" if agrees else "Taxable value or tax component differs beyond configured tolerance"
        (matched_agree if agrees else value_diffs).append(combined)
        books.loc[bidx, "Recon Status"] = combined["Recon Category"]
        books.loc[bidx, "Matched Portal Source File"] = clean_text(prow.get("Source File", ""))
        books.loc[bidx, "Matched Portal Source Row"] = clean_text(prow.get("Source Row", ""))
        portal.loc[pidx, "Recon Status"] = combined["Recon Category"]

    # Unmatched items are categorized using only same-date/tax-bucket candidates.
    for bidx, brow in books.iterrows():
        if bidx in used_books:
            continue
        bdate = date_norm(brow.get("Invoice Date", brow.get("Voucher Date", "")))
        btax = tax_bucket(brow.get("Taxable Value", 0))
        candidate_ids=set()
        if bdate:
            for tb in (btax-1,btax,btax+1):
                candidate_ids.update(portal_by_date_tax.get((bdate,tb),[]))
        potentials=[]
        for pidx in candidate_ids:
            if pidx in used_portal: continue
            prow=portal.loc[pidx]
            ns=name_sim(brow.get("Supplier Name",""),prow.get("Supplier Name",""))
            ins=invoice_sim(inv_key(brow),inv_key(prow))
            if ns>=70 or ins>=75:
                potentials.append(pidx)
        rec=brow.to_dict()
        if potentials:
            rec["Recon Category"]="Manual Review"
            rec["Review Reason"]="Possible same-date/tax-value candidate; invoice/supplier identity not conclusive"
            rec["Candidate Portal Rows"]=", ".join(str(x+1) for x in sorted(potentials)[:10])
            manual_review.append(rec)
            books.loc[bidx,"Recon Status"]="Manual Review"
        else:
            rec["Recon Category"]="Books Not in 8A"
            rec["Review Reason"]="No corroborated GSTR-8A match found"
            books_not.append(rec)
            books.loc[bidx,"Recon Status"]="Books Not in 8A"

    for pidx,prow in portal.iterrows():
        if pidx in used_portal: continue
        rec=prow.to_dict()
        rec["Recon Category"]="Portal Not in Books"
        rec["Review Reason"]="No corroborated unique Books match found"
        portal_not.append(rec)
        portal.loc[pidx,"Recon Status"]="Portal Not in Books"

    for collection in [books_not,portal_not,value_diffs,manual_review]:
        for rec in collection:
            rec["User Decision"]=""
            rec["Decision Audit"]=""

    return {
        "Matched – Agree":pd.DataFrame(matched_agree),
        "Books Not in 8A":pd.DataFrame(books_not),
        "Portal Not in Books":pd.DataFrame(portal_not),
        "Value Tax Differences":pd.DataFrame(value_diffs),
        "Manual Review":pd.DataFrame(manual_review),
        "Books Processed":books.drop(columns=["_match_key"],errors="ignore"),
        "Portal Processed":portal.drop(columns=["_match_key"],errors="ignore"),
    }


def style_sheet(ws, freeze="A2", autofilter=True):
    ws.freeze_panes = freeze
    if autofilter and ws.max_row >= 1 and ws.max_column >= 1:
        ws.auto_filter.ref = ws.dimensions
    header_fill = PatternFill("solid", fgColor="17365D")
    header_font = Font(color="FFFFFF", bold=True)
    thin_gray = Side(style="thin", color="D9E1F2")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=thin_gray)
    ws.row_dimensions[1].height = 30
    for col_idx in range(1, ws.max_column + 1):
        letter = get_column_letter(col_idx)
        max_len = 10
        for row_idx in range(1, min(ws.max_row, 150) + 1):
            val = ws.cell(row_idx, col_idx).value
            if val is not None:
                max_len = max(max_len, min(len(str(val)), 42))
        ws.column_dimensions[letter].width = min(max_len + 2, 32)


def write_df(wb, sheet_name, df, decision_dropdown=False):
    ws = wb.create_sheet(sheet_name)
    if df is None or df.empty:
        ws.append(["No records"])
        style_sheet(ws)
        return ws
    df = df.copy()
    # Excel does not accept timezone-aware timestamps; stringify objects safely.
    df = df.where(pd.notna(df), "")
    ws.append(list(df.columns))
    for row in df.itertuples(index=False, name=None):
        out = []
        for val in row:
            if isinstance(val, pd.Timestamp):
                val = val.to_pydatetime()
            elif hasattr(val, "item"):
                try:
                    val = val.item()
                except Exception:
                    pass
            if isinstance(val, (dict, list, tuple, set)):
                val = str(val)
            out.append(val)
        ws.append(out)
    style_sheet(ws)
    if decision_dropdown and "User Decision" in df.columns:
        col = list(df.columns).index("User Decision") + 1
        letter = get_column_letter(col)
        dv = DataValidation(type="list", formula1='"Accept as Reconciled,Reject"', allow_blank=True)
        dv.error = "Select Accept as Reconciled or Reject."
        dv.errorTitle = "Invalid Decision"
        dv.prompt = "Choose the reviewer decision."
        dv.promptTitle = "Reviewer Decision"
        ws.add_data_validation(dv)
        dv.add(f"{letter}2:{letter}{max(ws.max_row, 2)}")
    # Highlight difference columns
    for idx, colname in enumerate(df.columns, start=1):
        if "Difference" in str(colname):
            letter = get_column_letter(idx)
            ws.conditional_formatting.add(
                f"{letter}2:{letter}{ws.max_row}",
                CellIsRule(operator="notEqual", formula=["0"], fill=PatternFill("solid", fgColor="FCE4D6"))
            )
    return ws


def create_workbook(output_path, raw_books, raw_portal, dedup_books, duplicate_voucher_audit, portal_dups, results, tolerance, entity, gstin, fy_label):
    wb = Workbook()
    summary = wb.active
    summary.title = "CA Dashboard"
    summary.append(["GST ITC RECONCILIATION DASHBOARD", fy_label])
    summary.append(["Entity", entity])
    summary.append(["GSTIN", gstin])
    summary.append(["Tolerance (₹)", tolerance])
    summary.append(["Generated On", datetime.now().strftime("%d-%m-%Y %H:%M:%S")])
    summary.append([])
    summary.append(["Reconciliation Category", "Transaction Count"])
    categories = ["Matched – Agree", "Books Not in 8A", "Portal Not in Books", "Value Tax Differences", "Manual Review"]
    for cat in categories:
        df = results.get(cat, pd.DataFrame())
        summary.append([cat, 0 if df is None else len(df)])
    summary.append([])
    summary.append(["Control", "Count"])
    summary.append(["Raw Books Rows", len(raw_books)])
    summary.append(["Unique Books Vouchers (deduplicated)", len(dedup_books)])
    repeated_count = duplicate_voucher_audit.get("Audit Status", pd.Series(dtype=str)).eq("Repeated voucher occurrence across source ledgers").sum()
    excluded_journal_count = duplicate_voucher_audit.get("Audit Status", pd.Series(dtype=str)).eq("Excluded from reconciliation: blank Particulars Journal transfer").sum()
    summary.append(["Repeated Voucher Occurrences (audit)", int(repeated_count)])
    summary.append(["Blank Particulars Journal rows excluded", int(excluded_journal_count)])
    summary.append(["Raw GSTR-8A Rows", len(raw_portal)])
    summary.append(["Duplicate 8A Rows", len(portal_dups)])
    summary.append([])
    summary.append(["Note", "Matched status compares taxable value, IGST, CGST, SGST and cess within configured tolerance."])
    summary.append(["Note", "GSTR-8A presence alone does not establish ITC eligibility. CA review is required."])
    summary.freeze_panes = "A7"
    summary.column_dimensions["A"].width = 48
    summary.column_dimensions["B"].width = 58
    for row in [1, 7, 13]:
        for cell in summary[row]:
            cell.fill = PatternFill("solid", fgColor="17365D")
            cell.font = Font(color="FFFFFF", bold=True)
    summary["A1"].font = Font(size=16, bold=True, color="FFFFFF")
    summary.row_dimensions[1].height = 28

    write_df(wb, "Matched – Agree", results["Matched – Agree"])
    write_df(wb, "Books Not in 8A", results["Books Not in 8A"], True)
    write_df(wb, "Portal Not in Books", results["Portal Not in Books"], True)
    write_df(wb, "Value Tax Differences", results["Value Tax Differences"], True)
    write_df(wb, "Manual Review", results["Manual Review"], True)
    write_df(wb, "Books Voucher Summary", dedup_books)
    write_df(wb, "Duplicate Voucher Audit", duplicate_voucher_audit)
    write_df(wb, "Duplicate 8A Invoice Keys", portal_dups)
    write_df(wb, "Books Raw Consolidated", raw_books)
    write_df(wb, "GSTR-8A Raw", raw_portal)

    # Methodology sheet
    method = wb.create_sheet("Methodology & Controls")
    notes = [
        ["Control / Methodology", "Description"],
        ["Voucher deduplication", "Voucher numbers are globally deduplicated across selected Books ledgers. Blank voucher numbers are retained separately and flagged. Blank-Particulars Journal transfer entries are excluded from reconciliation totals but preserved in Raw Books Consolidated and Duplicate Voucher Audit with an exclusion status."],
        ["Matching key", "Exact normalized invoice/voucher number with supplier identity corroboration; GSTIN used when available. Controlled fuzzy cross-match requires exact invoice date and taxable value difference under Rs.1. All matches are one-to-one."],
        ["Amount comparison", "Taxable Value, IGST, CGST, SGST and Cess compared against configured tolerance."],
        ["Tolerance", str(tolerance) + " INR per field; user-configurable at run time."],
        ["Manual review", "Missing identifiers and duplicate GSTR-8A invoice keys are classified for review."],
        ["ITC eligibility", "Not concluded automatically. GSTR-8A match does not itself establish eligibility."],
        ["Source preservation", "Raw consolidated Books and GSTR-8A rows are included in output workbook."],
        ["Limitations", "MVP does not handle complex amendments/credit notes as netting logic; such cases require manual review."],
    ]
    for row in notes:
        method.append(row)
    style_sheet(method, freeze="A2", autofilter=False)
    method.column_dimensions["A"].width = 30
    method.column_dimensions["B"].width = 110
    for row in method.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(output_path)




def guess_mapping(field, columns):
    aliases = {
        "Voucher No": ["voucher no", "voucher number", "vch no", "voucherno", "voucher"],
        "Voucher Date": ["voucher date", "vch date", "date"],
        "Supplier GSTIN": ["gstin", "supplier gstin", "party gstin", "gst registration"],
        "Supplier Name": ["supplier name", "party name", "ledger name", "name of supplier", "particulars"],
        "Invoice No": ["invoice no", "bill no", "reference", "ref no", "supplier invoice no"],
        "Invoice Date": ["invoice date", "bill date"],
        "Taxable Value": ["taxable value", "taxable amount", "assessable value"],
        "IGST": ["igst", "integrated tax"], "CGST": ["cgst", "central tax"],
        "SGST": ["sgst", "state tax"], "Cess": ["cess"]}
    lows = {str(c).strip().lower(): c for c in columns}
    for alias in aliases.get(field, []):
        for low, original in lows.items():
            if alias in low:
                return str(original)
    # Tally columnar ledger exports frequently use Voucher No. as the
    # supplier invoice reference when no separate invoice/reference column exists.
    if field == "Invoice No":
        for low, original in lows.items():
            if low in {"voucher no.", "voucher no", "voucher number"}:
                return str(original)
    return "<Not mapped>"


def auto_mapping(field, columns, source_type="books"):
    """Map fields by normalized heading aliases; no user dropdown required."""
    names = [str(c) for c in columns]
    norm = {c: re.sub(r"[^a-z0-9]+", " ", c.lower()).strip() for c in names}
    exact = {
        "Supplier GSTIN": ["gstin of supplier", "gstin uin", "supplier gstin", "gstin"],
        "Supplier Name": ["trade legal name", "particulars", "supplier name", "party name"],
        "Invoice No": ["invoice number", "invoice no", "voucher no", "voucher number"],
        "Invoice Date": ["invoice date", "invoice date"],
        "Voucher No": ["invoice number", "voucher no", "voucher number"],
        "Voucher Date": ["invoice date", "date", "voucher date"],
        "Taxable Value": ["taxable value", "taxable amount", "assessable value"],
        "IGST": ["integrated tax", "igst"],
        "CGST": ["central tax", "cgst"],
        "SGST": ["state ut tax", "state tax", "sgst"],
        "Cess": ["cess"],
    }
    # Prefer exact/whole normalized aliases before substring candidates.
    for alias in exact.get(field, []):
        for col in names:
            if norm[col] == alias:
                return col
    for alias in exact.get(field, []):
        for col in names:
            if alias in norm[col]:
                # Avoid matching tax amount as taxable value and tax components as other tax fields.
                if field == "Taxable Value" and ("tax amount" in norm[col] or "tax" == norm[col]):
                    continue
                return col
    return None


def auto_standardize_books(df, source_name):
    """Auto-standardize Tally columnar exports using object-safe mixed-value columns."""
    out = pd.DataFrame(index=df.index)

    def source_series(field, default=""):
        col = auto_mapping(field, df.columns)
        if not col:
            exact = {str(c).strip().casefold(): c for c in df.columns}
            col = exact.get(str(field).strip().casefold())
        if col and col in df.columns:
            return pd.Series(df[col].to_numpy(dtype=object), index=df.index, dtype=object)
        return pd.Series([default] * len(df), index=df.index, dtype=object)

    out["Voucher No"] = source_series("Voucher No")
    out["Voucher Type"] = source_series("Voucher Type")
    out["Voucher Date"] = source_series("Voucher Date")
    out["Supplier GSTIN"] = source_series("Supplier GSTIN")
    out["Supplier Name"] = source_series("Supplier Name")
    out["Invoice No"] = source_series("Invoice No")
    out["Invoice Date"] = source_series("Invoice Date")
    # Tally exports often use Voucher No as the supplier invoice identifier.
    if out["Invoice No"].map(clean_text).eq("").all():
        out["Invoice No"] = out["Voucher No"].copy().astype(object)
    if out["Invoice Date"].map(clean_text).eq("").all():
        out["Invoice Date"] = out["Voucher Date"].copy().astype(object)

    columns = [str(c) for c in df.columns]
    taxable_cols = [c for c in columns if re.search(r"purchase\s+(gst|igst)", c.lower()) and not re.search(r"return|tax free", c.lower())]
    igst_cols = [c for c in columns if "input igst" in c.lower() or "input tax igst" in c.lower() or re.search(r"input\s+i\s*gst", c.lower())]
    cgst_cols = [c for c in columns if "cgst input" in c.lower() or "input tax cgst" in c.lower() or "expense input- cgst" in c.lower()]
    sgst_cols = [c for c in columns if "sgst input" in c.lower() or "input tax sgst" in c.lower() or "expense input- sgst" in c.lower()]
    cess_cols = [c for c in columns if "cess" in c.lower()]

    def sum_cols(cols):
        if not cols:
            return pd.Series(0.0, index=df.index, dtype=float)
        return df[cols].apply(lambda col: col.map(to_number)).sum(axis=1).astype(float)

    out["Taxable Value"] = sum_cols(taxable_cols)
    out["IGST"] = sum_cols(igst_cols)
    out["CGST"] = sum_cols(cgst_cols)
    out["SGST"] = sum_cols(sgst_cols)
    out["Cess"] = sum_cols(cess_cols)
    out["Source File"] = source_name
    out["Source Row"] = [int(i) + 1 for i in df.index]
    out["Supplier GSTIN"] = out["Supplier GSTIN"].map(normalize_gstin).astype(object)
    out["Invoice No Original"] = out["Invoice No"].map(clean_text).astype(object)
    out["Invoice Key"] = out["Invoice No"].map(normalize_invoice).astype(object)
    out["Voucher No"] = out["Voucher No"].map(clean_text).astype(object)
    out["Supplier Name"] = out["Supplier Name"].map(clean_text).astype(object)
    return out


def auto_standardize_portal(df, source_name):
    mapping = {field: auto_mapping(field, df.columns, "portal") for field in FIELDS}
    # GSTR-8A invoice number is the document key; supplier name and GSTIN are explicitly labeled.
    out = standardize_df(df, mapping, source_name)
    return out


def read_uploaded(upload, source_type="books"):
    """Read uploaded Excel using detected Tally header row or GSTR-8A invoice-detail sheet."""
    upload.seek(0)
    file_bytes = upload.getvalue()
    xls = pd.ExcelFile(BytesIO(file_bytes))

    if source_type == "portal":
        # GSTR-8A download has Notes/Read me tabs before transaction tabs.
        preferred = ["B2B", "B2BA", "B2B-CDNR", "B2B-CDNRA", "ECO", "ECOA"]
        sheet = next((name for name in preferred if name in xls.sheet_names), None)
        if sheet is None:
            sheet = xls.sheet_names[0]
        raw = pd.read_excel(BytesIO(file_bytes), sheet_name=sheet, header=None, dtype=object)
        # GSTR-8A B2B transaction table has two header levels:
        # supplier-level header followed by invoice-level headings.
        if sheet == "B2B":
            header_row = None
            for i in range(min(15, len(raw))):
                vals = [clean_text(v).lower() for v in raw.iloc[i].tolist()]
                if any("invoice number" == v for v in vals) and any("invoice date" == v for v in vals):
                    header_row = i
                    break
            if header_row is None:
                raise ValueError("Could not detect invoice-detail header row in GSTR-8A B2B sheet.")
            headers = []
            for j, value in enumerate(raw.iloc[header_row].tolist()):
                label = clean_text(value)
                if not label:
                    # Use parent header label if present; otherwise a stable blank label.
                    parent = clean_text(raw.iloc[header_row - 1, j]) if header_row > 0 else ""
                    label = parent if parent else f"Column {j+1}"
                headers.append(label)
            data = raw.iloc[header_row + 1:].copy()
            data.columns = headers
            data = data.dropna(how="all")
            # Ensure unique column names for tax labels that repeat.
            counts = {}
            unique = []
            for c in data.columns:
                counts[c] = counts.get(c, 0) + 1
                unique.append(c if counts[c] == 1 else f"{c} ({counts[c]})")
            data.columns = unique
            upload.seek(0)
            if data.empty:
                raise ValueError(f"{upload.name} has no transaction rows in {sheet} sheet.")
            return data
        # For other GSTR-8A sheets, locate a recognizable transaction header row.
        header_row = None
        for i in range(min(15, len(raw))):
            joined = " ".join(clean_text(v).lower() for v in raw.iloc[i].tolist())
            if "gstin of supplier" in joined and ("invoice" in joined or "note number" in joined):
                header_row = i
                break
        if header_row is None:
            raise ValueError(f"Could not detect transaction headers in GSTR-8A sheet {sheet}.")
        data = raw.iloc[header_row + 1:].copy()
        data.columns = [clean_text(v) or f"Column {j+1}" for j, v in enumerate(raw.iloc[header_row].tolist())]
        data = data.dropna(how="all")
        upload.seek(0)
        return data

    # Tally columnar exports have title/report rows before their true column headings.
    raw = pd.read_excel(BytesIO(file_bytes), sheet_name=xls.sheet_names[0], header=None, dtype=object)
    header_row = None
    for i in range(min(30, len(raw))):
        vals = [clean_text(v).lower() for v in raw.iloc[i].tolist()]
        if "date" in vals and any("particular" in v for v in vals):
            header_row = i
            break
    if header_row is None:
        # Fallback to ordinary Excel first-row headers.
        data = pd.read_excel(BytesIO(file_bytes), sheet_name=xls.sheet_names[0], dtype=object)
    else:
        data = raw.iloc[header_row + 1:].copy()
        data.columns = [clean_text(v) or f"Column {j+1}" for j, v in enumerate(raw.iloc[header_row].tolist())]
        data = data.dropna(how="all")
    data.columns = [str(c).strip() for c in data.columns]
    particulars_col = next((c for c in data.columns if "particular" in str(c).lower()), None)
    if particulars_col:
        data = data.loc[data[particulars_col].map(clean_text).str.casefold().ne("grand total")].copy()
    upload.seek(0)
    if data.empty:
        raise ValueError(f"{upload.name} has no data rows")
    return data


def reviewer_fingerprint(row):
    """Stable key for carrying reviewer decisions across refresh runs."""
    def pick(*names):
        for name in names:
            if name in row and clean_text(row.get(name, "")):
                return clean_text(row.get(name, ""))
        return ""
    invoice = pick("Invoice No", "Invoice Key", "8A Invoice No", "8A Invoice Key", "Voucher No", "8A Voucher No")
    supplier_gstin = pick("Supplier GSTIN", "8A Supplier GSTIN")
    supplier_name = pick("Supplier Name", "8A Supplier Name")
    inv_date = pick("Invoice Date", "8A Invoice Date", "Voucher Date", "8A Voucher Date")
    taxable = pick("Taxable Value", "8A Taxable Value")
    return "|".join(normalize_invoice(invoice),) if False else "¦".join([
        normalize_invoice(invoice), normalize_gstin(supplier_gstin),
        re.sub(r"[^A-Z0-9]", "", clean_text(supplier_name).upper()),
        clean_text(pd.to_datetime(inv_date, errors="coerce", dayfirst=True).date() if not pd.isna(pd.to_datetime(inv_date, errors="coerce", dayfirst=True)) else inv_date),
        str(round(to_number(taxable), 2))
    ])


def apply_reviewer_decisions(new_results, prior_results):
    """Carry decisions forward, segregate accepted/rejected records from system classifications."""
    decisions_by_key = {}
    review_categories = ["Books Not in 8A", "Portal Not in Books", "Value Tax Differences", "Manual Review"]
    for cat in review_categories:
        old = prior_results.get(cat, pd.DataFrame()) if isinstance(prior_results, dict) else pd.DataFrame()
        if old is None or old.empty or "User Decision" not in old.columns:
            continue
        for _, row in old.iterrows():
            decision = clean_text(row.get("User Decision", "Pending Review"))
            if decision in ("Accept as Reconciled", "Reject"):
                decisions_by_key[reviewer_fingerprint(row)] = (decision, clean_text(row.get("Decision Audit", "")))

    accepted_rows, rejected_rows = [], []
    for cat in review_categories:
        frame = new_results.get(cat, pd.DataFrame()).copy()
        if frame.empty:
            continue
        if "User Decision" not in frame.columns:
            frame["User Decision"] = "Pending Review"
        if "Decision Audit" not in frame.columns:
            frame["Decision Audit"] = ""
        keep_indices = []
        for idx, row in frame.iterrows():
            key = reviewer_fingerprint(row)
            decision, audit = decisions_by_key.get(key, ("Pending Review", ""))
            frame.at[idx, "User Decision"] = decision
            if audit and not clean_text(frame.at[idx, "Decision Audit"]):
                frame.at[idx, "Decision Audit"] = audit
            if decision == "Accept as Reconciled":
                accepted = row.to_dict()
                accepted["User Decision"] = decision
                accepted["Decision Audit"] = audit
                accepted["Original Recon Category"] = cat
                accepted["Reviewer Outcome"] = "Reviewer Accepted (not system matched)"
                accepted_rows.append(accepted)
            elif decision == "Reject":
                rejected = row.to_dict()
                rejected["User Decision"] = decision
                rejected["Decision Audit"] = audit
                rejected["Original Recon Category"] = cat
                rejected["Reviewer Outcome"] = "Reviewer Rejected"
                rejected_rows.append(rejected)
            else:
                keep_indices.append(idx)
        new_results[cat] = frame.loc[keep_indices].reset_index(drop=True)
    new_results["Reviewer Accepted"] = pd.DataFrame(accepted_rows)
    new_results["Reviewer Rejected"] = pd.DataFrame(rejected_rows)
    return new_results


st.set_page_config(page_title="GST Reconciliation MVP", page_icon="🧾", layout="wide")
st.title("🧾 GST Reconciliation MVP")
st.caption("Invoice-wise Books vs GSTR-8A reconciliation • Runs within Streamlit • Files processed in this app session")
with st.sidebar:
    st.header("Entity & settings")
    entity = st.text_input("Entity name", "")
    gstin = st.text_input("Recipient GSTIN", "")
    fy_label = st.text_input("Financial year", "FY 2025-26")
    tolerance = st.number_input("Tolerance (₹ per tax field)", min_value=0.0, value=0.50, step=0.10, format="%.2f")

left, right = st.columns([1, 1])
with left:
    books_uploads = st.file_uploader("Upload Tally Books ledger Excel files (any number)", type=["xlsx", "xls"], accept_multiple_files=True, key="books_files")
with right:
    portal_upload = st.file_uploader("Upload GSTR-8A Excel file", type=["xlsx", "xls"], accept_multiple_files=False, key="portal_file")

if books_uploads:
    st.success(f"{len(books_uploads)} Books file(s) selected — no fixed file count limit.")
    with st.expander("Selected Books files", expanded=False):
        for f in books_uploads: st.write("•", f.name)
if portal_upload: st.success(f"GSTR-8A selected: {portal_upload.name}")

if books_uploads and portal_upload:
    try:
        books_dfs = [read_uploaded(f) for f in books_uploads]
        portal_df = read_uploaded(portal_upload, source_type="portal")
        with st.expander("Preview detected headers and source rows", expanded=False):
            for file, df in zip(books_uploads, books_dfs):
                st.markdown(f"**Books: {file.name}**")
                st.caption("Detected columns: " + " | ".join(str(c) for c in df.columns))
                st.dataframe(df.head(5), use_container_width=True, hide_index=True)
            st.markdown(f"**GSTR-8A: {portal_upload.name}**")
            st.caption("Detected columns: " + " | ".join(str(c) for c in portal_df.columns))
            st.dataframe(portal_df.head(5), use_container_width=True, hide_index=True)
        st.subheader("Automatic column detection")
        st.success("Columns are detected automatically. No manual mapping is required.")
        all_maps = {f"books_{i}": {field: auto_mapping(field, df.columns) for field in FIELDS}
                    for i, df in enumerate(books_dfs)}
        portal_map = {field: auto_mapping(field, portal_df.columns, "portal") for field in FIELDS}
        with st.expander("Show detected fields and exceptions", expanded=False):
            for i, (file, df) in enumerate(zip(books_uploads, books_dfs)):
                st.markdown(f"**{file.name}**")
                st.write({field: (col if col else "Not detected") for field, col in all_maps[f"books_{i}"].items()})
            st.markdown(f"**GSTR-8A: {portal_upload.name}**")
            st.write({field: (col if col else "Not detected") for field, col in portal_map.items()})
        matching_mode = st.selectbox(
            "Reconciliation matching method",
            [
                "Macro-aligned: Invoice No + supplier corroboration",
                "Strict: GSTIN + Invoice No",
                "Invoice No + Supplier Name (GSTIN fallback)",
            ],
            index=0,
            key="matching_mode_selector",
            help="Choose the matching basis. Refresh reruns the reconciliation with this selected method."
        )
        run_col, refresh_col = st.columns([3, 2])
        with run_col:
            run_clicked = st.button("▶ Run reconciliation", type="primary", use_container_width=True, key="run_reconciliation")
        with refresh_col:
            refresh_clicked = st.button(
                "↻ Refresh reconciliation",
                use_container_width=True,
                key="refresh_reconciliation",
                help="Re-run reconciliation using the currently uploaded Books files, GSTR-8A file, tolerance, and selected matching method."
            )
        if run_clicked or refresh_clicked:
            if not entity.strip(): st.error("Please enter Entity name in the sidebar.")
            elif not gstin.strip(): st.error("Please enter recipient GSTIN in the sidebar.")
            elif not portal_map.get("Supplier GSTIN") or not portal_map.get("Invoice No"):
                st.error("Auto-detection could not identify Supplier GSTIN or Invoice No in GSTR-8A. Please verify the uploaded workbook format.")
            else:
                with st.spinner("Consolidating files and reconciling invoice-wise..."):
                    books_frames = [auto_standardize_books(df, file.name) for file, df in zip(books_uploads, books_dfs)]
                    raw_books = pd.concat(books_frames, ignore_index=True)
                    raw_portal = auto_standardize_portal(portal_df, portal_upload.name)
                    dedup_books, duplicate_voucher_audit = unique_voucher_books(raw_books)
                    portal_processed, portal_dups = aggregate_portal_duplicates(raw_portal)
                    prior_results = st.session_state.get("recon_results", {})
                    results = reconcile(dedup_books, portal_processed, float(tolerance), matching_mode)
                    results = apply_reviewer_decisions(results, prior_results)
                    st.session_state["recon_results"] = results
                    st.session_state["recon_context"] = (raw_books, raw_portal, dedup_books, duplicate_voucher_audit, portal_dups, float(tolerance), entity, gstin, fy_label, matching_mode)
                st.success("Reconciliation completed.")

    except Exception as exc:
        st.error(f"Unable to process uploaded source file: {exc}")
        with st.expander("Technical details (for troubleshooting)", expanded=True):
            import traceback
            st.code(traceback.format_exc())

if "recon_results" in st.session_state:
    results = st.session_state["recon_results"]
    ctx = st.session_state["recon_context"]
    raw_books, raw_portal, dedup_books, duplicate_voucher_audit, portal_dups, tol, ent, gst, fy, active_matching_mode = ctx
    st.subheader("Reconciliation dashboard")
    st.caption(f"Active matching method: {active_matching_mode}")
    cats = ["Matched – Agree", "Books Not in 8A", "Portal Not in Books", "Value Tax Differences", "Manual Review", "Reviewer Accepted", "Reviewer Rejected"]
    metrics = st.columns(len(cats))
    for col, cat in zip(metrics, cats): col.metric(cat, len(results.get(cat, pd.DataFrame())))
    tabs = st.tabs(cats)
    for tab, cat in zip(tabs, cats):
        with tab:
            frame = results.get(cat, pd.DataFrame())
            st.caption(f"{len(frame):,} record(s)")
            if not frame.empty:
                if "User Decision" in frame.columns and cat in [
                    "Books Not in 8A", "Portal Not in Books", "Value Tax Differences", "Manual Review"
                ]:
                    # Editable reviewer decision dropdown per row, persisted in Streamlit session state.
                    decision_options = [
                        "Pending Review",
                        "Accept as Reconciled",
                        "Reject",
                        "Keep for Manual Review",
                    ]
                    edited_frame = st.data_editor(
                        frame,
                        use_container_width=True,
                        hide_index=True,
                        key=f"user_decision_editor_{cat}",
                        column_config={
                            "User Decision": st.column_config.SelectboxColumn(
                                "User Decision",
                                help="Select the reviewer decision for this reconciliation record.",
                                options=decision_options,
                                required=True,
                            ),
                            "Decision Audit": st.column_config.TextColumn(
                                "Decision Audit",
                                help="Reviewer audit note; enter a brief explanation if needed.",
                            ),
                        },
                        disabled=[c for c in frame.columns if c not in ["User Decision", "Decision Audit"]],
                    )
                    # Save the edited decisions into the active results so the export includes them.
                    st.session_state["recon_results"][cat] = edited_frame.copy()
                    results[cat] = edited_frame.copy()
                else:
                    st.dataframe(frame, use_container_width=True, hide_index=True)
            else:
                st.info("No records in this category.")
    output = BytesIO()
    create_workbook(output, raw_books, raw_portal, dedup_books, duplicate_voucher_audit, portal_dups, results, tol, ent, gst, fy)
    output.seek(0)
    st.download_button("⬇ Download Excel reconciliation workbook", data=output.getvalue(), file_name="GST_Reconciliation_Report.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary", use_container_width=True)
    st.caption("Use ↻ Refresh reconciliation above to recalculate from the currently uploaded source files. The downloaded .xlsx is a report, not a VBA-enabled workbook; an in-Excel Refresh button requires a macro-enabled .xlsm template.")
    st.caption("Review note: GSTR-8A matching alone does not establish ITC eligibility. Validate results, amendments/credit notes, and source mapping before final use.")
