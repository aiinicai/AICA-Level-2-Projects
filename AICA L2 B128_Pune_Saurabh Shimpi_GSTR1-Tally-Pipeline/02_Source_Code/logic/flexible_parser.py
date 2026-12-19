"""Layout-agnostic, data-driven PDF & text extraction helpers.

Combines PyMuPDF spatial block/coordinate inspection, semantic column mapping
for bordered and borderless tables, multi-layout key-value resolution, date
normalization, role-aware GSTIN attribution, and deterministic tax synthesis.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import pymupdf as fitz

from config import INDIAN_STATE_CODES

# Unified synonym table replacing hardcoded vendor-specific patterns.
FIELD_SYNONYMS: dict[str, tuple[str, ...]] = {
    "invoice_number": (
        "Inv serial No.",
        "Inv Serial No",
        "Tax Invoice No.",
        "Tax Invoice No",
        "Invoice Number",
        "Invoice No.",
        "Invoice No",
        "Inv. No.",
        "Inv No.",
        "Inv No",
        "Invoice #",
        "Bill Number",
        "Bill No.",
        "Bill No",
        "Voucher No.",
        "Voucher No",
        "Document No.",
        "Document No",
        "Doc No.",
        "Doc No",
        "Credit Note No.",
        "Debit Note No.",
        "Receipt No.",
        "Reference Number",
        "Ref. No.",
        "Ref No",
    ),
    "invoice_date": (
        "Invoice Date",
        "Date of Invoice",
        "Date of Issue",
        "Issue Date",
        "Bill Date",
        "Document Date",
        "Doc Date",
        "Voucher Date",
        "Txn Date",
        "Dated",
        "Date",
    ),
    "supplier_name": (
        "Supplier Name",
        "Details of Supplier",
        "Supplier",
        "Sold By",
        "Billed By",
        "Issued By",
        "Seller Name",
        "Seller",
        "Consignor",
    ),
    "recipient_name": (
        "Details of Recipient",
        "Recipient Name",
        "Recipient",
        "Billed To",
        "Bill To",
        "Buyer Name",
        "Buyer",
        "Customer Name",
        "Customer",
        "Party Name",
        "Party",
        "Sold To",
        "Consignee",
        "M/s",
    ),
    "place_of_supply": (
        "Place of Supply",
        "POS",
        "Name of State",
        "Supply State",
        "Delivery State",
        "Destination State",
        "State Name",
        "State Code",
    ),
    "taxable_value": (
        "Total Taxable Value",
        "Total Taxable Amount",
        "Taxable Value",
        "Taxable Amount",
        "Taxable Amt",
        "Assessable Value",
        "Basic Amount",
        "Sub Total",
        "Subtotal",
        "Total Before Tax",
        "Total Excl. Tax",
        "Net Value",
    ),
    "cgst_amount": (
        "Total CGST",
        "Output CGST",
        "Add: CGST",
        "CGST Amount",
        "CGST Amt",
        "Central Tax",
        "CGST",
    ),
    "sgst_amount": (
        "Total SGST",
        "Output SGST",
        "Add: SGST",
        "SGST Amount",
        "SGST Amt",
        "State Tax",
        "UTGST",
        "SGST",
    ),
    "igst_amount": (
        "Total IGST",
        "Output IGST",
        "Add: IGST",
        "IGST Amount",
        "IGST Amt",
        "Integrated Tax",
        "IGST",
    ),
    "cess_amount": (
        "Total Cess",
        "Compensation Cess",
        "GST Cess",
        "Cess",
    ),
    "round_off": (
        "Round Off",
        "Rounding Off",
        "Rounded Off",
        "Rounding",
    ),
    "invoice_total": (
        "Total Invoice Value",
        "Grand Total",
        "Invoice Total",
        "Total Invoice Amount",
        "Total Amount",
        "Net Payable",
        "Amount Payable",
        "Payable Amount",
        "Bill Amount",
        "Net Total",
        "Total Value",
    ),
}

TABLE_COLUMN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "taxable": ("taxable", "assessable", "basic val", "net val", "amount", "amt", "value", "total"),
    "hsn": ("hsn", "sac", "hsn/sac", "tariff"),
    "description": ("description", "particulars", "item", "service", "product", "goods", "details"),
    "uqc": ("uqc", "uom", "unit", "per"),
    "qty": ("qty", "quantity", "nos", "units"),
    "unit_price": ("unit price", "rate/unit", "price", "mrp", "rate"),
    "cgst": ("cgst", "central tax"),
    "sgst": ("sgst", "state tax", "utgst"),
    "igst": ("igst", "integrated tax"),
    "gst_rate": ("gst %", "gst%", "tax %", "tax rate", "gst rate", "igst %"),
    "total_tax": ("tax amt", "tax amount", "gst amt", "gst amount", "total tax"),
}

COMMON_UQC_CODES: tuple[str, ...] = (
    "NOS", "PCS", "KGS", "BOX", "SER", "MTR", "SET", "UNT", "LTR",
    "BAG", "BTL", "CTN", "DOZ", "GMS", "HRS", "KLR", "KME", "MLT",
    "MTS", "PAC", "PRS", "QTL", "ROL", "SQF", "SQM", "TON", "YDS", "OTH",
)

STANDARD_GST_SLABS: tuple[float, ...] = (0.0, 0.25, 3.0, 5.0, 12.0, 18.0, 28.0)

_INV_NO_SKIP: frozenset[str] = frozenset(
    {
        "DATED", "DATE", "GSTIN", "GSTIN/UNIQUE", "UNIQUE", "NUMBER", "NO",
        "INVOICE", "TAX", "VALUE", "AMOUNT", "PAGE", "OF", "NA", "N/A", "NIL",
    }
)


def parse_num(value: str | float | int | None) -> float:
    """Convert localized INR strings ('₹ 1,24,500.50', '9.00%') into float."""
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = re.sub(r"[,₹RsINR%\s]", "", str(value or ""), flags=re.IGNORECASE)
    if not cleaned or cleaned in ("-", ".", "+"):
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def normalize_invoice_date(raw: str) -> str:
    """Normalize diverse Indian/ISO/Month-name dates into DD-MM-YYYY (or trimmed input)."""
    txt = re.sub(r"\s+", " ", (raw or "").strip()).strip(".,;:- ")
    if not txt:
        return ""
    for fmt in (
        "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y",
        "%Y-%m-%d", "%Y/%m/%d",
        "%d-%b-%Y", "%d %b %Y", "%d-%B-%Y", "%d %B %Y",
        "%d-%b-%y", "%d %b %y", "%d/%m/%y", "%d-%m-%y", "%d.%m.%y",
        "%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y",
        "%B %d.%Y", "%b %d.%Y",
    ):
        try:
            return datetime.strptime(txt, fmt).strftime("%d-%m-%Y")
        except ValueError:
            continue
    return txt


def extract_spatial_blocks_text(page: fitz.Page) -> str:
    """Build column-aware readable text from PyMuPDF spatial blocks."""
    try:
        blocks = page.get_text("blocks") or []
    except Exception:
        return ""
    text_blocks = [
        (float(b[0]), float(b[1]), float(b[2]), float(b[3]), str(b[4] or "").strip())
        for b in blocks
        if len(b) >= 5 and str(b[4] or "").strip() and (len(b) < 7 or b[6] == 0)
    ]
    if not text_blocks:
        return ""
    # Sort top-to-bottom within ~8pt Y-bands, then left-to-right
    text_blocks.sort(key=lambda b: (round(b[1] / 8.0), b[0]))
    return "\n".join(b[4] for b in text_blocks)


def _match_header_role(cell_text: str) -> str | None:
    low = re.sub(r"\s+", " ", (cell_text or "")).strip().lower()
    if not low:
        return None
    # Ordered checks so specific tax/taxable headers match before generic "rate"/"amount"
    for role in ("cgst", "sgst", "igst", "hsn", "description", "uqc", "qty", "gst_rate", "total_tax", "unit_price", "taxable"):
        for kw in TABLE_COLUMN_KEYWORDS[role]:
            if kw in low:
                return role
    return None


def _parse_rows_as_table(rows: list[list[str | None]]) -> dict[str, Any] | None:
    """Flexibly map any tabular row matrix (bordered or whitespace-aligned) to invoice totals & items."""
    if len(rows) < 2:
        return None

    # Locate the most header-like row in the first 4 rows
    best_hdr_idx = -1
    best_hdr_hits = 0
    for idx in range(min(4, len(rows))):
        hits = sum(1 for cell in rows[idx] if _match_header_role(cell or "") is not None)
        if hits > best_hdr_hits:
            best_hdr_hits = hits
            best_hdr_idx = idx

    if best_hdr_idx < 0 or best_hdr_hits < 2:
        return None

    # Merge stacked 2-row sub-headers if the next row has Rate/Amt/Tax sub-labels
    header_end = best_hdr_idx + 1
    if header_end < len(rows):
        nxt_txt = " ".join((c or "").strip().lower() for c in rows[header_end])
        if any(k in nxt_txt for k in ("rate", "amt", "amount", "%")) and not re.search(r"\d{3,}", nxt_txt):
            header_end += 1

    header_rows = rows[best_hdr_idx:header_end]
    col_count = max(len(r) for r in rows)
    headers: list[str] = []
    for c in range(col_count):
        parts = []
        for hr in header_rows:
            val = re.sub(r"\s+", " ", (hr[c] if c < len(hr) else "") or "").strip().lower()
            if val:
                parts.append(val)
        headers.append(" ".join(parts))

    taxable_idx = hsn_idx = desc_idx = uqc_idx = qty_idx = price_idx = gst_rate_idx = total_tax_idx = None
    cgst_cols: list[int] = []
    sgst_cols: list[int] = []
    igst_cols: list[int] = []

    active_group = ""
    for idx, h in enumerate(headers):
        if "cgst" in h or "central tax" in h:
            active_group = "cgst"
        elif "sgst" in h or "state tax" in h or "utgst" in h:
            active_group = "sgst"
        elif "igst" in h or "integrated tax" in h:
            active_group = "igst"
        elif any(k in h for k in ("taxable", "assessable", "basic", "net val", "hsn", "sac", "description", "particular", "qty", "quantity", "uqc", "uom", "total")):
            active_group = ""

        if any(k in h for k in ("taxable", "assessable", "basic val", "net val")) and taxable_idx is None:
            taxable_idx = idx
        elif ("hsn" in h or "sac" in h or "tariff" in h) and hsn_idx is None:
            hsn_idx = idx
        elif any(k in h for k in ("description", "particular", "item", "service", "product", "goods")) and desc_idx is None:
            desc_idx = idx
        elif any(k in h for k in ("uqc", "uom", "unit")) and "price" not in h and uqc_idx is None:
            uqc_idx = idx
        elif ("qty" in h or "quantity" in h) and qty_idx is None:
            qty_idx = idx
        elif any(k in h for k in ("cgst", "central tax")) or (active_group == "cgst" and any(k in h for k in ("rate", "amt", "amount", "%"))):
            cgst_cols.append(idx)
        elif any(k in h for k in ("sgst", "state tax", "utgst")) or (active_group == "sgst" and any(k in h for k in ("rate", "amt", "amount", "%"))):
            sgst_cols.append(idx)
        elif any(k in h for k in ("igst", "integrated tax")) or (active_group == "igst" and any(k in h for k in ("rate", "amt", "amount", "%"))):
            igst_cols.append(idx)
        elif active_group == "" and any(k in h for k in ("gst %", "gst%", "tax %", "tax rate", "gst rate")) and gst_rate_idx is None:
            gst_rate_idx = idx
        elif active_group == "" and any(k in h for k in ("tax amt", "tax amount", "gst amt", "gst amount", "total tax")) and total_tax_idx is None:
            total_tax_idx = idx
        elif any(k in h for k in ("unit price", "price", "mrp", "rate")) and "%" not in h and active_group == "" and price_idx is None:
            price_idx = idx
        elif any(k in h for k in ("amount", "amt", "value", "total")) and taxable_idx is None and active_group == "" and idx not in cgst_cols and idx not in sgst_cols and idx not in igst_cols:
            # Fallback to Amount/Value column only when no explicit Taxable/Assessable column existed
            taxable_idx = idx

    if taxable_idx is None:
        return None

    def _pick_rate_amt(col_indices: list[int], row: list[str | None]) -> tuple[float, float]:
        if not col_indices:
            return 0.0, 0.0
        raw_cells = [(row[i] if i < len(row) else "") or "" for i in col_indices]
        non_empty = [c.strip() for c in raw_cells if c and c.strip()]
        if not non_empty:
            return 0.0, 0.0
        if len(non_empty) >= 2:
            return parse_num(non_empty[0]), parse_num(non_empty[-1])
        single = non_empty[0]
        if "%" in single:
            return parse_num(single), 0.0
        return 0.0, parse_num(single)

    total_row = None
    data_rows: list[list[str | None]] = []
    for r in rows[header_end:]:
        row_txt = " ".join((c or "").strip() for c in r).lower()
        if not row_txt.strip():
            continue
        if "total invoice value" in row_txt or "reverse charge" in row_txt or "grand total" in row_txt:
            continue
        if re.search(r"\b(?:sub\s*total|subtotal|total)\b", row_txt):
            total_row = r
            continue
        cell_val = parse_num(r[taxable_idx] if taxable_idx < len(r) else "")
        if cell_val > 0:
            data_rows.append(r)

    if not data_rows and total_row is None:
        return None

    items: list[dict[str, Any]] = []
    for dr in data_rows:
        dr_tax = parse_num((dr[taxable_idx] if taxable_idx < len(dr) else "") or "")
        dr_cr, dr_ca = _pick_rate_amt(cgst_cols, dr)
        dr_sr, dr_sa = _pick_rate_amt(sgst_cols, dr)
        dr_ir, dr_ia = _pick_rate_amt(igst_cols, dr)
        dr_hsn = re.sub(r"\D", "", (dr[hsn_idx] if hsn_idx is not None and hsn_idx < len(dr) else "") or "")
        dr_desc = re.sub(r"\s+", " ", (dr[desc_idx] if desc_idx is not None and desc_idx < len(dr) else "") or "").strip()
        dr_desc = re.sub(r"\bTotal\b\s+[\d,.\s]+$", "", dr_desc, flags=re.IGNORECASE).strip()
        dr_uqc = re.sub(r"[^A-Za-z]", "", (dr[uqc_idx] if uqc_idx is not None and uqc_idx < len(dr) else "") or "").upper()
        dr_qty = parse_num((dr[qty_idx] if qty_idx is not None and qty_idx < len(dr) else "") or "") or 1.0
        dr_price = parse_num((dr[price_idx] if price_idx is not None and price_idx < len(dr) else "") or "")
        explicit_rate = parse_num((dr[gst_rate_idx] if gst_rate_idx is not None and gst_rate_idx < len(dr) else "") or "")
        explicit_tot_tax = parse_num((dr[total_tax_idx] if total_tax_idx is not None and total_tax_idx < len(dr) else "") or "")

        rate = (dr_cr + dr_sr) if (dr_cr + dr_sr) > 0 else (dr_ir or explicit_rate)
        if rate == 0.0 and dr_tax > 0:
            tax_sum = (dr_ca + dr_sa + dr_ia) or explicit_tot_tax
            if tax_sum > 0:
                rate = round((tax_sum / dr_tax) * 100, 1)
        if explicit_tot_tax > 0 and (dr_ca + dr_sa + dr_ia) == 0:
            dr_ca = round(explicit_tot_tax / 2.0, 2)
            dr_sa = round(explicit_tot_tax - dr_ca, 2)

        items.append(
            {
                "description": dr_desc or "Goods / Services",
                "hsn_sac": dr_hsn,
                "uqc": dr_uqc or ("SER" if dr_hsn.startswith("99") else "NOS"),
                "quantity": dr_qty,
                "unit_price": dr_price or (round(dr_tax / dr_qty, 2) if dr_qty else dr_tax),
                "taxable_value": dr_tax,
                "gst_rate": rate or 18.0,
                "cgst_amount": dr_ca,
                "sgst_amount": dr_sa,
                "igst_amount": dr_ia,
                "cess_amount": 0.0,
            }
        )

    if total_row is not None:
        taxable_val = parse_num((total_row[taxable_idx] if taxable_idx < len(total_row) else "") or "")
        c_rate, c_amt = _pick_rate_amt(cgst_cols, total_row)
        s_rate, s_amt = _pick_rate_amt(sgst_cols, total_row)
        i_rate, i_amt = _pick_rate_amt(igst_cols, total_row)
    else:
        taxable_val = round(sum(it["taxable_value"] for it in items), 2)
        c_amt = round(sum(it["cgst_amount"] for it in items), 2)
        s_amt = round(sum(it["sgst_amount"] for it in items), 2)
        i_amt = round(sum(it["igst_amount"] for it in items), 2)
        c_rate = s_rate = i_rate = 0.0

    if items:
        dr_cr, dr_ca = _pick_rate_amt(cgst_cols, data_rows[0]) if data_rows else (0.0, 0.0)
        dr_sr, dr_sa = _pick_rate_amt(sgst_cols, data_rows[0]) if data_rows else (0.0, 0.0)
        dr_ir, dr_ia = _pick_rate_amt(igst_cols, data_rows[0]) if data_rows else (0.0, 0.0)
        if c_rate == 0.0:
            c_rate = dr_cr
        if c_amt == 0.0 and items:
            c_amt = round(sum(it["cgst_amount"] for it in items), 2) or dr_ca
        if s_rate == 0.0:
            s_rate = dr_sr
        if s_amt == 0.0 and items:
            s_amt = round(sum(it["sgst_amount"] for it in items), 2) or dr_sa
        if i_rate == 0.0:
            i_rate = dr_ir
        if i_amt == 0.0 and items:
            i_amt = round(sum(it["igst_amount"] for it in items), 2) or dr_ia
        if taxable_val == 0.0:
            taxable_val = round(sum(it["taxable_value"] for it in items), 2)

    if taxable_val <= 0:
        return None

    return {
        "taxable_value": taxable_val,
        "cgst_rate": c_rate,
        "cgst_amount": c_amt,
        "sgst_rate": s_rate,
        "sgst_amount": s_amt,
        "igst_rate": i_rate,
        "igst_amount": i_amt,
        "line_items": items,
    }


def extract_borderless_table_from_text(raw_text: str) -> dict[str, Any] | None:
    """Detect borderless whitespace/pipe-separated tables in raw sorted PDF text."""
    lines = [ln.rstrip() for ln in (raw_text or "").splitlines() if ln.strip()]
    for start_idx, ln in enumerate(lines[:60]):
        low = ln.lower()
        kw_hits = sum(
            1
            for k in ("description", "particular", "item", "hsn", "sac", "qty", "rate", "taxable", "amount", "cgst", "sgst", "igst")
            if k in low
        )
        if kw_hits < 2:
            continue
        # Split on 2+ spaces or pipes
        cols = [c.strip() for c in re.split(r"\s{2,}|\|", ln) if c.strip()]
        if len(cols) < 3:
            continue
        matrix: list[list[str | None]] = [cols]
        for body_ln in lines[start_idx + 1 : start_idx + 40]:
            b_low = body_ln.lower()
            if any(stop in b_low for stop in ("amount in words", "bank details", "terms & conditions", "authorised signatory")):
                break
            row_cells = [c.strip() for c in re.split(r"\s{2,}|\|", body_ln) if c.strip()]
            if len(row_cells) >= 2:
                matrix.append(row_cells)
        parsed = _parse_rows_as_table(matrix)
        if parsed:
            return parsed
    return None


def extract_flexible_table_from_page(page: fitz.Page, fallback_text: str = "") -> dict[str, Any] | None:
    """Try PyMuPDF bordered tables first, then borderless column alignment fallback."""
    try:
        finder = page.find_tables()
    except Exception:
        finder = None

    best_tbl: dict[str, Any] | None = None
    best_score = -1
    for tbl in getattr(finder, "tables", []) or []:
        rows = tbl.extract() or []
        parsed = _parse_rows_as_table(rows)
        if not parsed:
            continue
        # Score tables with explicit tax splits + more items higher (so tax summary beats tiny header box)
        has_tax_split = 1 if (parsed.get("cgst_amount", 0) > 0 or parsed.get("sgst_amount", 0) > 0 or parsed.get("igst_amount", 0) > 0) else 0
        score = has_tax_split * 100 + len(parsed.get("line_items") or []) * 10 + (1 if parsed.get("taxable_value", 0) > 0 else 0)
        if score > best_score:
            best_score = score
            best_tbl = parsed

    if best_tbl is not None:
        return best_tbl
    if fallback_text:
        return extract_borderless_table_from_text(fallback_text)
    return None


def resolve_gstin_roles(text: str, candidates: list[str]) -> tuple[str | None, str | None]:
    """Assign Supplier vs Recipient GSTIN using section labels before falling back to order."""
    if not candidates:
        return None, None
    if len(candidates) == 1:
        pos = text.upper().find(candidates[0])
        ctx = text[max(0, pos - 140) : pos].lower() if pos >= 0 else ""
        if re.search(r"(?:bill\s*to|billed\s*to|buyer|recipient|customer|consignee)", ctx) and not re.search(
            r"(?:supplier|seller|sold\s*by|from|billed\s*by)", ctx
        ):
            return None, candidates[0]
        return candidates[0], None

    sup_kw = re.compile(r"(?:supplier|seller|sold\s*by|from|issued\s*by|consignor|arn-)", re.IGNORECASE)
    rec_kw = re.compile(r"(?:bill\s*to|billed\s*to|buyer|recipient|customer|consignee|party)", re.IGNORECASE)

    sup_scored: list[tuple[int, int, str]] = []
    rec_scored: list[tuple[int, int, str]] = []
    upper = text.upper()
    for idx, g in enumerate(candidates):
        pos = upper.find(g)
        ctx = text[max(0, pos - 150) : pos] if pos >= 0 else ""
        s_score = 2 if sup_kw.search(ctx) else 0
        r_score = 2 if rec_kw.search(ctx) else 0
        if idx == 0:
            s_score += 1
        elif idx == 1:
            r_score += 1
        sup_scored.append((s_score - r_score, -idx, g))
        rec_scored.append((r_score - s_score, -idx, g))

    supplier = max(sup_scored)[2]
    remaining = [x for x in rec_scored if x[2] != supplier]
    recipient = max(remaining)[2] if remaining else None
    return supplier, recipient


def find_labeled_text_value(
    text: str,
    labels: tuple[str, ...],
    value_pattern: str = r"([^\n]+)",
    max_lines_ahead: int = 3,
) -> str:
    """Flexibly find a field value whether inline (`Label: Val`) or stacked vertically."""
    for lbl in labels:
        esc = re.escape(lbl).replace(r"\ ", r"\s*")
        # Strategy A: Inline on same line (`Label : Value` or `Label   Value`)
        m_inline = re.search(
            rf"(?:^|\b){esc}[ \t]*[:\-=]?[ \t]+{value_pattern}",
            text,
            re.IGNORECASE | re.MULTILINE,
        )
        if m_inline and m_inline.group(1).strip():
            return m_inline.group(1).strip()

    # Strategy B: Vertically stacked / multi-line gap (`Label\n:\nValue`)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for idx, ln in enumerate(lines):
        for lbl in labels:
            if re.fullmatch(rf"{re.escape(lbl)}\s*[:\-]?", ln, re.IGNORECASE):
                for look in range(1, min(max_lines_ahead + 1, len(lines) - idx)):
                    cand = lines[idx + look].lstrip(":- ").strip()
                    if not cand:
                        continue
                    m_val = re.match(value_pattern, cand, re.IGNORECASE)
                    if m_val and m_val.group(1).strip():
                        return m_val.group(1).strip()
    return ""


def find_labeled_amount(
    text: str,
    labels: tuple[str, ...],
    use_last: bool = True,
) -> float:
    """Flexibly find a currency amount near a label (tolerating inline rates like 'CGST @ 9%  900.00')."""
    best_val = 0.0
    for lbl in labels:
        esc = re.escape(lbl).replace(r"\ ", r"\s*")
        # Match end-of-line or separated amount after optional `@ 9%` / `(9%)` / `:`
        pat = re.compile(
            rf"\b{esc}(?:\s*\([^)\n]{{1,35}}\))?(?:\s*(?:@\s*\d+(?:\.\d+)?%?|\d+(?:\.\d+)?\s*%))?\s*[:\-=]?\s*(?:₹|Rs\.?|INR)?\s*([\-+]?[\d,]+\.\d{{1,2}}|[\-+]?[\d,]{{2,}})",
            re.IGNORECASE,
        )
        matches = list(pat.finditer(text))
        if matches:
            chosen = matches[-1] if use_last else matches[0]
            val = parse_num(chosen.group(1))
            if val != 0.0:
                return val
            best_val = val
    return best_val


def extract_generic_line_items(lines: list[str], is_inter: bool = False, default_rate: float = 18.0) -> list[dict[str, Any]]:
    """Extract line items across arbitrary column orders when geometric tables are unavailable."""
    uqc_alt = "|".join(COMMON_UQC_CODES)
    # Pattern 1: <sl?> <desc> <hsn> <uqc> <qty> <rate> <taxable> <gst%> <tax>
    p_full = re.compile(
        rf"^(?:\d{{1,3}}\s*[|\.)\s]+)?(.{{2,90}}?)\s+(\d{{4,8}})\s+({uqc_alt})\s+"
        r"([\d,.]+)\s+([\d,.]+)\s+([\d,.]+)\s+([\d.]+)%?\s+([\d,.]+)$",
        re.IGNORECASE,
    )
    # Pattern 2: <sl?> <desc> <hsn> (<uqc>)? <qty> <unit_price> <amount>
    p_qty_amt = re.compile(
        rf"^(?:\d{{1,3}}\s*[|\.)\s]+)?([A-Za-z].{{2,80}}?)\s+(\d{{4,8}})\s+(?:({uqc_alt})\s+)?"
        r"([\d,.]+)\s+([\d,]+\.\d{1,2}|[\d,]+)\s+([\d,]+\.\d{1,2})$",
        re.IGNORECASE,
    )
    # Pattern 3: <sl?> <desc> <hsn 4-8> <amount>
    p_hsn_amt = re.compile(
        r"^(?:\d{1,3}\s*[|\.)\s]+)?([A-Za-z].{3,90}?)\s+(\d{4,8})\s+(?:₹|Rs\.?)?\s*([\d,]+\.\d{2})$",
        re.IGNORECASE,
    )

    items: list[dict[str, Any]] = []
    for raw_ln in lines:
        ln = re.sub(r"\s+", " ", raw_ln.replace("|", "  ")).strip()
        if re.search(r"\b(?:total|sub\s*total|cgst|sgst|igst|round\s*off)\b", ln, re.IGNORECASE):
            continue
        m1 = p_full.match(ln)
        if m1:
            taxable = parse_num(m1.group(6))
            rate = parse_num(m1.group(7))
            tax = parse_num(m1.group(8))
            items.append(
                {
                    "description": m1.group(1).strip(),
                    "hsn_sac": m1.group(2).strip(),
                    "uqc": m1.group(3).upper(),
                    "quantity": parse_num(m1.group(4)) or 1.0,
                    "unit_price": parse_num(m1.group(5)) or taxable,
                    "taxable_value": taxable,
                    "gst_rate": rate,
                    "cgst_amount": 0.0 if is_inter else round(tax / 2.0, 2),
                    "sgst_amount": 0.0 if is_inter else round(tax - round(tax / 2.0, 2), 2),
                    "igst_amount": tax if is_inter else 0.0,
                    "cess_amount": 0.0,
                }
            )
            continue
        m2 = p_qty_amt.match(ln)
        if m2:
            qty = parse_num(m2.group(4)) or 1.0
            price = parse_num(m2.group(5))
            taxable = parse_num(m2.group(6))
            tax = round(taxable * (default_rate / 100.0), 2)
            items.append(
                {
                    "description": m2.group(1).strip(),
                    "hsn_sac": m2.group(2).strip(),
                    "uqc": (m2.group(3) or "NOS").upper(),
                    "quantity": qty,
                    "unit_price": price,
                    "taxable_value": taxable,
                    "gst_rate": default_rate,
                    "cgst_amount": 0.0 if is_inter else round(tax / 2.0, 2),
                    "sgst_amount": 0.0 if is_inter else round(tax - round(tax / 2.0, 2), 2),
                    "igst_amount": tax if is_inter else 0.0,
                    "cess_amount": 0.0,
                }
            )
            continue
        m3 = p_hsn_amt.match(ln)
        if m3 and len(m3.group(2)) in (4, 6, 8):
            taxable = parse_num(m3.group(3))
            if taxable > 0:
                tax = round(taxable * (default_rate / 100.0), 2)
                hsn = m3.group(2)
                items.append(
                    {
                        "description": m3.group(1).strip(),
                        "hsn_sac": hsn,
                        "uqc": "SER" if hsn.startswith("99") else "NOS",
                        "quantity": 1.0,
                        "unit_price": taxable,
                        "taxable_value": taxable,
                        "gst_rate": default_rate,
                        "cgst_amount": 0.0 if is_inter else round(tax / 2.0, 2),
                        "sgst_amount": 0.0 if is_inter else round(tax - round(tax / 2.0, 2), 2),
                        "igst_amount": tax if is_inter else 0.0,
                        "cess_amount": 0.0,
                    }
                )
    return items


def synthesize_missing_taxes(
    taxable_val: float,
    cgst_amt: float,
    sgst_amt: float,
    igst_amt: float,
    cess_amt: float,
    round_off: float,
    invoice_total: float,
    is_inter: bool,
) -> tuple[float, float, float, float, float, float, float, float]:
    """Deterministically reconcile missing taxable or tax split when totals match a standard GST slab."""
    cgst_rate = sgst_rate = igst_rate = 0.0
    tax_sum = cgst_amt + sgst_amt + igst_amt

    if taxable_val > 0 and tax_sum > 0 and invoice_total == 0.0:
        invoice_total = round(taxable_val + tax_sum + cess_amt + round_off, 2)
    elif taxable_val == 0.0 and invoice_total > 0 and tax_sum > 0:
        taxable_val = round(invoice_total - tax_sum - cess_amt - round_off, 2)
    elif taxable_val > 0 and tax_sum == 0.0 and invoice_total > taxable_val:
        diff = round(invoice_total - taxable_val - cess_amt - round_off, 2)
        eff_pct = (diff / taxable_val) * 100.0 if taxable_val else 0.0
        if any(abs(eff_pct - slab) <= 1.5 for slab in STANDARD_GST_SLABS if slab > 0):
            if is_inter:
                igst_amt = diff
            else:
                cgst_amt = round(diff / 2.0, 2)
                sgst_amt = round(diff - cgst_amt, 2)

    if taxable_val > 0:
        if cgst_amt > 0:
            cgst_rate = round((cgst_amt / taxable_val) * 100.0, 2)
        if sgst_amt > 0:
            sgst_rate = round((sgst_amt / taxable_val) * 100.0, 2)
        if igst_amt > 0:
            igst_rate = round((igst_amt / taxable_val) * 100.0, 2)

    return taxable_val, cgst_rate, cgst_amt, sgst_rate, sgst_amt, igst_rate, igst_amt, invoice_total


def clean_pos_lookup(raw_text: str) -> tuple[str, str]:
    """Extract state code & state name cleanly across varied POS wording."""
    pos_code = ""
    pos_name = ""
    m_pos = re.search(
        r"(?:Place\s*of\s*Supply(?:\s*\(?POS\)?)?|Name\s*of\s*State|Supply\s*State|Delivery\s*State)"
        r"[ \t]*[:\-]?[ \t]*(?:([0-9]{2})\s*[-–]?\s*)?([A-Za-z &]+?)(?:\s*\(?([0-9]{2})\)?)?(?:\n|$)",
        raw_text,
        re.IGNORECASE,
    )
    if m_pos:
        for grp in (x for x in m_pos.groups() if x):
            s = grp.strip()
            if s.isdigit() and len(s) == 2:
                pos_code = s
            else:
                pos_name = s
    if not pos_code:
        m_sc = re.search(
            r"State\s*(?:Name\s*:\s*[A-Za-z ]+[,\s]+)?Code[ \t]*[:\-]?[ \t]*(\d{2})\b",
            raw_text,
            re.IGNORECASE,
        )
        if m_sc:
            pos_code = m_sc.group(1).strip()
    if not pos_code and pos_name:
        low_n = pos_name.lower()
        for code, name in INDIAN_STATE_CODES.items():
            if name.lower() in low_n or low_n in name.lower():
                pos_code = code
                break
    return pos_code, pos_name
