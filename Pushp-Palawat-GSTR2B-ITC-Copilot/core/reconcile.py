"""Deterministic 4-way reconciliation of the purchase register against GSTR-2B."""
from difflib import SequenceMatcher

import pandas as pd

from .clean import financial_year
from .loader import AMOUNTS

EXACT = "Exact Match"
MISMATCH = "Value / Tax Mismatch"
MISSING_2B = "Missing in GSTR-2B"
MISSING_BOOKS = "Missing in Books"
BUCKETS = [EXACT, MISMATCH, MISSING_2B, MISSING_BOOKS]

TAX_HEADS = ["igst", "cgst", "sgst", "cess"]
PROBABLE_DAYS = 5


def to_documents(rows: pd.DataFrame) -> list[dict]:
    """One record per document. Line items are summed; repeated identical rows are duplicates."""
    groups, seen, duplicates = {}, set(), []
    for row in rows.to_dict("records"):
        if pd.isna(row["invoice_date"]):
            row["invoice_date"] = None
        number = row["invoice_key"] or f"BLANK-{row['row_id']}"
        key = (row["gstin"], row["doc_type"], number, financial_year(row["invoice_date"]))
        fingerprint = key + (row["invoice_date"], row["description"]) + tuple(row[a] for a in AMOUNTS)
        if fingerprint in seen:
            duplicates.append(_document(row, key, duplicate=True))
            continue
        seen.add(fingerprint)
        if key in groups:
            doc = groups[key]
            for amount in AMOUNTS:
                doc[amount] = round(doc[amount] + row[amount], 2)
            doc["row_ids"].append(row["row_id"])
        else:
            groups[key] = _document(row, key, duplicate=False)
    return list(groups.values()) + duplicates


def _document(row, key, duplicate):
    doc = {f: row[f] for f in ["gstin", "doc_type", "vendor_name", "vendor_email", "invoice_no",
                               "invoice_key", "invoice_date"] + AMOUNTS}
    doc.update(key=key, duplicate=duplicate, row_ids=[row["row_id"]])
    return doc


def _tax(doc) -> float:
    return round(sum(doc[h] for h in TAX_HEADS), 2)


def _within(a: float, b: float, tolerance: float) -> bool:
    return round(abs(a - b), 2) <= tolerance


def _differences(books, gstr, tolerance) -> list[str]:
    reasons = []
    if books["invoice_date"] != gstr["invoice_date"]:
        reasons.append("Date differs")
    if not _within(books["taxable"], gstr["taxable"], tolerance):
        reasons.append("Taxable value differs")
    reasons += [f"{h.upper()} differs" for h in TAX_HEADS
                if not _within(books[h], gstr[h], tolerance)]
    return reasons


def _result(books, gstr, bucket, reasons, tolerance, probable=False):
    one = books or gstr
    record = {
        "bucket": bucket,
        "needs_review": probable,
        "duplicate": bool(one["duplicate"]),
        "reasons": "; ".join(reasons),
        "gstin": one["gstin"],
        "vendor_name": (books or {}).get("vendor_name") or (gstr or {}).get("vendor_name", ""),
        "vendor_email": (books or {}).get("vendor_email", ""),
        "doc_type": one["doc_type"],
    }
    for prefix, doc in (("books", books), ("b2b", gstr)):
        record[f"{prefix}_invoice_no"] = doc["invoice_no"] if doc else ""
        record[f"{prefix}_date"] = doc["invoice_date"] if doc else None
        for amount in AMOUNTS:
            record[f"{prefix}_{amount}"] = doc[amount] if doc else 0.0
        record[f"{prefix}_tax"] = _tax(doc) if doc else 0.0
        record[f"{prefix}_row_ids"] = doc["row_ids"] if doc else []
    record["tax_difference"] = round(record["books_tax"] - record["b2b_tax"], 2)

    at_risk = 0.0
    if books and (bucket == MISSING_2B or books["duplicate"]):
        at_risk = max(_tax(books), 0.0)
    elif books and gstr and bucket == MISMATCH:
        # Head by head: tax booked under IGST is not supported by CGST/SGST in GSTR-2B.
        excess = sum(max(books[h] - gstr[h], 0.0) for h in TAX_HEADS)
        at_risk = excess if excess > tolerance else 0.0
    record["itc_at_risk"] = round(at_risk, 2)
    return record


def reconcile(books_rows: pd.DataFrame, gstr_rows: pd.DataFrame, tolerance: float = 1.0) -> pd.DataFrame:
    books, gstr = to_documents(books_rows), to_documents(gstr_rows)
    results, used_books, used_gstr = [], set(), set()

    def pair(i, j, probable=False):
        used_books.add(i)
        used_gstr.add(j)
        reasons = _differences(books[i], gstr[j], tolerance)
        if probable:
            reasons.insert(0, "Probable match: invoice number differs")
        bucket = MISMATCH if reasons else EXACT
        results.append(_result(books[i], gstr[j], bucket, reasons, tolerance, probable))

    # Pass 1: same GSTIN, document type, invoice number and financial year.
    index = {d["key"]: j for j, d in enumerate(gstr) if not d["duplicate"]}
    for i, doc in enumerate(books):
        if not doc["duplicate"] and doc["key"] in index:
            pair(i, index[doc["key"]])

    # Pass 2: same GSTIN and amounts, close date, different invoice number.
    by_vendor = {}
    for j, doc in enumerate(gstr):
        if j not in used_gstr and not doc["duplicate"]:
            by_vendor.setdefault((doc["gstin"], doc["doc_type"]), []).append(j)
    candidates = []
    for i, b in enumerate(books):
        if i in used_books or b["duplicate"] or b["invoice_date"] is None:
            continue
        for j in by_vendor.get((b["gstin"], b["doc_type"]), []):
            g = gstr[j]
            if g["invoice_date"] is None:
                continue
            days = abs((b["invoice_date"] - g["invoice_date"]).days)
            if (days <= PROBABLE_DAYS and _within(b["taxable"], g["taxable"], tolerance)
                    and _within(_tax(b), _tax(g), tolerance)):
                similarity = SequenceMatcher(None, b["invoice_key"], g["invoice_key"]).ratio()
                candidates.append((-similarity, days, i, j))
    for _, _, i, j in sorted(candidates):
        if i not in used_books and j not in used_gstr:
            pair(i, j, probable=True)

    # Whatever is left is one-sided. Extra duplicate copies are reported as mismatches.
    for i, doc in enumerate(books):
        if i not in used_books:
            if doc["duplicate"]:
                results.append(_result(doc, None, MISMATCH, ["Duplicate row in books"], tolerance, True))
            else:
                results.append(_result(doc, None, MISSING_2B, [], tolerance))
    for j, doc in enumerate(gstr):
        if j not in used_gstr:
            if doc["duplicate"]:
                results.append(_result(None, doc, MISMATCH, ["Duplicate row in GSTR-2B"], tolerance, True))
            else:
                results.append(_result(None, doc, MISSING_BOOKS, [], tolerance))
    return pd.DataFrame(results)


def summarise(results: pd.DataFrame) -> pd.DataFrame:
    table = []
    for bucket in BUCKETS:
        part = results[results["bucket"] == bucket]
        table.append({"Category": bucket, "Documents": len(part),
                      **{label: round(float(part[column].sum()), 2) for label, column in [
                          ("Books taxable", "books_taxable"), ("Books tax", "books_tax"),
                          ("GSTR-2B taxable", "b2b_taxable"), ("GSTR-2B tax", "b2b_tax"),
                          ("ITC at risk", "itc_at_risk")]}})
    return pd.DataFrame(table)
