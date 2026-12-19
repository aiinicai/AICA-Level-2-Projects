"""Multi-Signal Duplicate & Similar Invoice Detector (Logical Layer).

Checks incoming invoices against existing workspace records and earlier records
in the same batch based on:
  - Invoice Number + Party/GSTIN
  - Amount (Total & Taxable) + Date + Party/GSTIN
  - Similar dataset match (Party/GSTIN + Amount within same month/year)
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from .models import InvoiceRecord


def _norm_inv_no(inv_no: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (inv_no or "").upper())


def _norm_party(name: str) -> str:
    cleaned = re.sub(r"\b(PVT|PRIVATE|LTD|LIMITED|LLP|MUTUAL\s*FUND|MF)\b", "", (name or "").upper())
    return re.sub(r"[^A-Z0-9]+", " ", cleaned).strip()


def _party_matches(a: InvoiceRecord, b: InvoiceRecord) -> tuple[bool, str]:
    gst_a = (a.recipient_gstin or "").upper().strip()
    gst_b = (b.recipient_gstin or "").upper().strip()
    if gst_a and gst_b:
        if gst_a == gst_b:
            return True, f"same GSTIN ({gst_a})"
        return False, ""
    na = _norm_party(a.recipient_name)
    nb = _norm_party(b.recipient_name)
    if na and nb:
        ratio = SequenceMatcher(None, na, nb).ratio()
        if ratio >= 0.85:
            return True, f"similar party ({a.recipient_name})"
    return False, ""


def _same_month_year(date_a: str, date_b: str) -> bool:
    pa = (date_a or "").split("-")
    pb = (date_b or "").split("-")
    return len(pa) == 3 and len(pb) == 3 and pa[1] == pb[1] and pa[2] == pb[2]


def _month_year_key(date_str: str) -> str:
    parts = (date_str or "").split("-")
    return f"{parts[1]}-{parts[2]}" if len(parts) == 3 else ""


def _check_pair(
    candidate: InvoiceRecord,
    cand_inv: str,
    cand_tot: float,
    cand_tax: float,
    existing: InvoiceRecord,
) -> tuple[bool, int | None, str]:
    """Evaluate all 5 duplicate rules for a single candidate vs existing record."""
    if candidate.id is not None and existing.id is not None and candidate.id == existing.id:
        return False, None, ""

    ex_inv = _norm_inv_no(existing.invoice_number)
    ex_tot = round(float(existing.invoice_total), 2)
    ex_tax = round(float(existing.taxable_value), 2)
    same_party, party_desc = _party_matches(candidate, existing)
    same_date = bool(candidate.invoice_date and candidate.invoice_date == existing.invoice_date)
    same_total = abs(cand_tot - ex_tot) <= 1.0 and cand_tot > 0
    same_taxable = abs(cand_tax - ex_tax) <= 1.0 and cand_tax > 0
    same_inv = bool(cand_inv and ex_inv and cand_inv == ex_inv)

    ref_label = f"{existing.invoice_number or existing.source_file} ({existing.source_file})"

    # 1. Exact duplicate: Invoice No + Party/GSTIN + Date + Amount
    if same_inv and same_party and same_date and same_total:
        return (
            True,
            existing.id,
            f"Exact duplicate of {ref_label}: matching Invoice No, Date ({existing.invoice_date}), "
            f"Amount (₹{ex_tot:,.2f}), and {party_desc}.",
        )

    # 2. Duplicate Invoice No + Party/GSTIN
    if same_inv and same_party:
        return (
            True,
            existing.id,
            f"Duplicate Invoice No '{existing.invoice_number}' for {party_desc} (matches {ref_label}).",
        )

    # 3. Same Amount + Same Date + Same Party/GSTIN (different invoice no or OCR variation)
    if same_party and same_date and (same_total or same_taxable):
        return (
            True,
            existing.id,
            f"Similar dataset match with {ref_label}: same Date ({existing.invoice_date}), "
            f"Amount (₹{ex_tot:,.2f}), and {party_desc}.",
        )

    # 4. Same Invoice No + Same Amount
    if same_inv and same_total:
        return (
            True,
            existing.id,
            f"Duplicate Invoice No '{existing.invoice_number}' with matching Amount (₹{ex_tot:,.2f}) in {ref_label}.",
        )

    # 5. Same Party/GSTIN + Exact Same Taxable & Total in same month/year
    if same_party and same_total and same_taxable and _same_month_year(candidate.invoice_date, existing.invoice_date):
        return (
            True,
            existing.id,
            f"Similar monthly entry with {ref_label}: {party_desc}, same Taxable (₹{ex_tax:,.2f}) "
            f"& Total (₹{ex_tot:,.2f}) in same month.",
        )

    return False, None, ""


class DuplicateIndex:
    """Hash-bucketed O(1) index preserving exact 5-rule duplicate semantics and insertion order."""

    def __init__(self, initial_pool: list[InvoiceRecord] | None = None) -> None:
        self._records: list[InvoiceRecord] = []
        self._by_inv: dict[str, list[int]] = {}
        self._by_date: dict[str, list[int]] = {}
        self._by_month_tot: dict[tuple[str, int], list[int]] = {}
        if initial_pool:
            self.extend(initial_pool)

    def add(self, record: InvoiceRecord) -> None:
        seq = len(self._records)
        self._records.append(record)
        inv_key = _norm_inv_no(record.invoice_number)
        if inv_key:
            self._by_inv.setdefault(inv_key, []).append(seq)
        if record.invoice_date:
            self._by_date.setdefault(record.invoice_date, []).append(seq)
            mkey = _month_year_key(record.invoice_date)
            tot = round(float(record.invoice_total), 2)
            if mkey and tot > 0:
                self._by_month_tot.setdefault((mkey, int(round(tot))), []).append(seq)

    def extend(self, records: list[InvoiceRecord]) -> None:
        for rec in records:
            self.add(rec)

    def find_duplicate(self, candidate: InvoiceRecord) -> tuple[bool, int | None, str]:
        cand_inv = _norm_inv_no(candidate.invoice_number)
        cand_tot = round(float(candidate.invoice_total), 2)
        cand_tax = round(float(candidate.taxable_value), 2)

        candidate_seqs: set[int] = set()
        if cand_inv:
            candidate_seqs.update(self._by_inv.get(cand_inv, ()))
        if candidate.invoice_date:
            candidate_seqs.update(self._by_date.get(candidate.invoice_date, ()))
            mkey = _month_year_key(candidate.invoice_date)
            if mkey and cand_tot > 0:
                tot_bin = int(round(cand_tot))
                for b in (tot_bin - 1, tot_bin, tot_bin + 1):
                    candidate_seqs.update(self._by_month_tot.get((mkey, b), ()))

        for seq in sorted(candidate_seqs):
            matched, match_id, reason = _check_pair(
                candidate, cand_inv, cand_tot, cand_tax, self._records[seq]
            )
            if matched:
                return True, match_id, reason

        return False, None, ""


def detect_duplicate_against_pool(
    candidate: InvoiceRecord,
    pool: list[InvoiceRecord] | DuplicateIndex,
) -> tuple[bool, int | None, str]:
    """Return (is_duplicate, matched_invoice_id, human_readable_reason)."""
    if isinstance(pool, DuplicateIndex):
        return pool.find_duplicate(candidate)

    cand_inv = _norm_inv_no(candidate.invoice_number)
    cand_tot = round(float(candidate.invoice_total), 2)
    cand_tax = round(float(candidate.taxable_value), 2)

    for existing in pool:
        matched, match_id, reason = _check_pair(candidate, cand_inv, cand_tot, cand_tax, existing)
        if matched:
            return True, match_id, reason

    return False, None, ""
