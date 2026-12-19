"""Deterministic Indian GST Validation & GSTR-1 Table Classifier.

Pure Python rule engine ensuring 100% mathematical and statutory compliance:
- 15-character GSTIN format + Mod-36 Luhn checksum verification
- State code & Place of Supply (POS) validation
- Intra-state (CGST+SGST) vs Inter-state (IGST) tax split verification
- Arithmetic checks (Taxable + Taxes + Round Off == Invoice Total)
- Line-item reconciliation & GSTR-1 table bucketing (4A B2B, 5 B2CL, 7 B2CS)
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from config import ARITHMETIC_TOLERANCE_INR, B2CL_THRESHOLD_INR, INDIAN_STATE_CODES, VALID_GST_RATES
from .models import InvoiceRecord, ValidationIssue

GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
GSTIN_CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def compute_gstin_check_char(prefix14: str) -> str:
    """Compute official 15th check digit for a 14-char GSTIN prefix."""
    factor = 1
    total = 0
    for ch in prefix14.upper():
        code_point = GSTIN_CHARSET.index(ch)
        digit = factor * code_point
        factor = 2 if factor == 1 else 1
        digit = (digit // 36) + (digit % 36)
        total += digit
    check_code = (36 - (total % 36)) % 36
    return GSTIN_CHARSET[check_code]


def validate_gstin(gstin: str | None) -> tuple[bool, str]:
    """Validate a 15-character GSTIN string (structure, state code, checksum)."""
    if not gstin:
        return False, "GSTIN is empty"
    cleaned = gstin.strip().upper()
    if len(cleaned) != 15:
        return False, f"GSTIN '{cleaned}' must be 15 characters (found {len(cleaned)})"
    if not GSTIN_REGEX.match(cleaned):
        return False, f"GSTIN '{cleaned}' fails statutory PAN/entity format"
    state_code = cleaned[:2]
    if state_code not in INDIAN_STATE_CODES:
        return False, f"GSTIN '{cleaned}' has unknown state code '{state_code}'"
    expected_check = compute_gstin_check_char(cleaned[:14])
    if cleaned[14] != expected_check:
        return (
            False,
            f"GSTIN '{cleaned}' checksum mismatch (expected '{expected_check}', got '{cleaned[14]}')",
        )
    return True, ""


def normalize_date_ddmmyyyy(raw_date: str) -> tuple[str, bool]:
    """Normalize various date strings to DD-MM-YYYY and indicate validity."""
    s = re.sub(r"\s+", " ", (raw_date or "").strip())
    if not s:
        return "", False
    # Handle OCR period between day & year (e.g. "May 12.2026" -> "May 12, 2026")
    s = re.sub(r"([A-Za-z]+\s+\d{1,2})\.\s*(\d{4})", r"\1, \2", s)
    formats = (
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%Y-%m-%d",
        "%B %d, %Y",
        "%b %d, %Y",
        "%d %B, %Y",
        "%d %b, %Y",
        "%d-%b-%Y",
        "%d-%B-%Y",
        "%d %b %Y",
        "%d %B %Y",
        "%d.%m.%Y",
    )
    for fmt in formats:
        try:
            dt = datetime.strptime(s, fmt)
            return dt.strftime("%d-%m-%Y"), True
        except ValueError:
            continue
    return s, False


def classify_gstr1_table(invoice: InvoiceRecord, has_errors: bool) -> str:
    """Bucket an invoice into GSTR-1 Tables 4A (B2B), 5 (B2CL), or 7 (B2CS)."""
    if has_errors:
        return "REVIEW_REQUIRED"

    has_valid_recipient_gstin = bool(
        invoice.recipient_gstin and validate_gstin(invoice.recipient_gstin)[0]
    )
    if has_valid_recipient_gstin:
        return "4A_B2B"

    if invoice.supply_type == "INTER" and invoice.invoice_total > B2CL_THRESHOLD_INR:
        return "5_B2CL"

    return "7_B2CS"


def validate_invoice(invoice: InvoiceRecord, client_state_code: str | None = None) -> InvoiceRecord:
    """Run all deterministic GST compliance checks and mutate validation fields."""
    issues: list[ValidationIssue] = []

    if invoice.extraction_method == "IMAGE_PREVIEW_NEEDED" and invoice.invoice_total <= 0:
        issues.append(
            ValidationIssue(
                "ERROR",
                "UNPARSED_IMAGE_PDF",
                "Scanned/non-text PDF could not be auto-extracted; use Preview to enter values.",
            )
        )

    # 1. Invoice Number & Date
    if not invoice.invoice_number.strip():
        issues.append(ValidationIssue("ERROR", "MISSING_INV_NO", "Invoice number is missing."))
    elif len(invoice.invoice_number.strip()) > 16:
        issues.append(
            ValidationIssue(
                "WARNING",
                "LONG_INV_NO",
                f"Invoice number '{invoice.invoice_number}' exceeds GST 16-char limit.",
            )
        )

    norm_date, date_ok = normalize_date_ddmmyyyy(invoice.invoice_date)
    if date_ok:
        invoice.invoice_date = norm_date
    else:
        issues.append(
            ValidationIssue(
                "ERROR",
                "INVALID_DATE",
                f"Invoice date '{invoice.invoice_date}' could not be parsed as DD-MM-YYYY.",
            )
        )

    # 2. Supplier GSTIN & State Code
    supplier_state = (invoice.supplier_state_code or "").strip()
    if invoice.supplier_gstin:
        invoice.supplier_gstin = invoice.supplier_gstin.strip().upper()
        ok, msg = validate_gstin(invoice.supplier_gstin)
        if not ok:
            issues.append(ValidationIssue("ERROR", "INVALID_SUPPLIER_GSTIN", msg))
        else:
            supplier_state = invoice.supplier_gstin[:2]
            invoice.supplier_state_code = supplier_state
    elif client_state_code:
        supplier_state = client_state_code.strip().zfill(2)
        invoice.supplier_state_code = supplier_state

    # 3. Recipient GSTIN (optional for B2C; if provided, must be valid)
    if invoice.recipient_gstin:
        invoice.recipient_gstin = invoice.recipient_gstin.strip().upper()
        if invoice.recipient_gstin in ("URP", "UNREGISTERED", "NONE", "N/A", "NULL"):
            invoice.recipient_gstin = None
        else:
            ok, msg = validate_gstin(invoice.recipient_gstin)
            if not ok:
                issues.append(ValidationIssue("ERROR", "INVALID_RECIPIENT_GSTIN", msg))

    # 4. Place of Supply (POS)
    pos_code = (invoice.place_of_supply_code or "").strip().zfill(2)
    if pos_code not in INDIAN_STATE_CODES:
        if invoice.recipient_gstin and len(invoice.recipient_gstin) >= 2 and invoice.recipient_gstin[:2] in INDIAN_STATE_CODES:
            pos_code = invoice.recipient_gstin[:2]
        elif supplier_state in INDIAN_STATE_CODES:
            pos_code = supplier_state
            issues.append(
                ValidationIssue(
                    "WARNING",
                    "POS_INFERRED",
                    f"Place of Supply was missing; defaulted to supplier state {pos_code}.",
                )
            )
        else:
            issues.append(
                ValidationIssue(
                    "ERROR",
                    "INVALID_POS",
                    f"Place of Supply state code '{invoice.place_of_supply_code}' is invalid.",
                )
            )
    invoice.place_of_supply_code = pos_code
    if pos_code in INDIAN_STATE_CODES:
        invoice.place_of_supply_name = INDIAN_STATE_CODES[pos_code]

    # 5. Determine Intra-State vs Inter-State Supply Type
    effective_supplier_state = supplier_state or (client_state_code or "")
    if effective_supplier_state and pos_code in INDIAN_STATE_CODES:
        invoice.supply_type = "INTRA" if effective_supplier_state == pos_code else "INTER"
    else:
        invoice.supply_type = "INTER" if invoice.igst_amount > 0 else "INTRA"

    # 6. Tax Split Consistency (Intra -> CGST+SGST, Inter -> IGST)
    if invoice.supply_type == "INTRA":
        if invoice.igst_amount > 0.01:
            issues.append(
                ValidationIssue(
                    "ERROR",
                    "INTRA_WITH_IGST",
                    f"Intra-state supply (State {effective_supplier_state} -> POS {pos_code}) cannot charge IGST (₹{invoice.igst_amount:,.2f}).",
                )
            )
        if abs(invoice.cgst_amount - invoice.sgst_amount) > 0.50:
            issues.append(
                ValidationIssue(
                    "ERROR",
                    "CGST_SGST_MISMATCH",
                    f"CGST (₹{invoice.cgst_amount:,.2f}) and SGST (₹{invoice.sgst_amount:,.2f}) must be equal.",
                )
            )
    else:
        if invoice.cgst_amount > 0.01 or invoice.sgst_amount > 0.01:
            issues.append(
                ValidationIssue(
                    "ERROR",
                    "INTER_WITH_CGST_SGST",
                    f"Inter-state supply (State {effective_supplier_state} -> POS {pos_code}) must charge IGST, not CGST/SGST.",
                )
            )

    # 7. Arithmetic Check: Taxable + CGST + SGST + IGST + Cess + RoundOff == Invoice Total
    computed_total = round(
        invoice.taxable_value
        + invoice.cgst_amount
        + invoice.sgst_amount
        + invoice.igst_amount
        + invoice.cess_amount
        + invoice.round_off,
        2,
    )
    diff = round(invoice.invoice_total - computed_total, 2)
    if abs(diff) > ARITHMETIC_TOLERANCE_INR:
        issues.append(
            ValidationIssue(
                "ERROR",
                "ARITHMETIC_MISMATCH",
                f"Taxable (₹{invoice.taxable_value:,.2f}) + Taxes + RoundOff = ₹{computed_total:,.2f}, "
                f"but Invoice Total is ₹{invoice.invoice_total:,.2f} (diff ₹{diff:,.2f}).",
            )
        )
    elif abs(diff) > 0.0:
        # Small paisa rounding difference within tolerance
        invoice.round_off = round(invoice.round_off + diff, 2)

    if invoice.taxable_value <= 0:
        issues.append(
            ValidationIssue(
                "ERROR",
                "NON_POSITIVE_TAXABLE",
                "Taxable value must be greater than zero.",
            )
        )

    # 8. Line Item Reconciliation & HSN / Rate checks
    if not invoice.line_items:
        issues.append(
            ValidationIssue(
                "WARNING",
                "NO_LINE_ITEMS",
                "No line items extracted; HSN Table 12 summary will be incomplete.",
            )
        )
    else:
        sum_item_taxable = round(sum(i.taxable_value for i in invoice.line_items), 2)
        if abs(sum_item_taxable - invoice.taxable_value) > ARITHMETIC_TOLERANCE_INR:
            issues.append(
                ValidationIssue(
                    "WARNING",
                    "LINE_SUM_MISMATCH",
                    f"Line items taxable sum (₹{sum_item_taxable:,.2f}) differs from header taxable (₹{invoice.taxable_value:,.2f}).",
                )
            )
        for idx, item in enumerate(invoice.line_items, start=1):
            if not item.hsn_sac or not item.hsn_sac.isdigit() or len(item.hsn_sac) not in (4, 6, 8):
                issues.append(
                    ValidationIssue(
                        "WARNING",
                        "HSN_FORMAT",
                        f"Line {idx}: HSN/SAC '{item.hsn_sac}' should be 4, 6, or 8 digits.",
                    )
                )
            if float(item.gst_rate) not in VALID_GST_RATES:
                issues.append(
                    ValidationIssue(
                        "WARNING",
                        "UNUSUAL_GST_RATE",
                        f"Line {idx}: GST rate {item.gst_rate}% is non-standard.",
                    )
                )

    # 9. Confidence Warning
    if invoice.extraction_confidence < 0.70:
        issues.append(
            ValidationIssue(
                "WARNING",
                "LOW_CONFIDENCE",
                f"Low extraction confidence ({invoice.extraction_confidence:.0%}). Please verify fields manually.",
            )
        )

    has_errors = any(i.severity == "ERROR" for i in issues)
    has_warnings = any(i.severity == "WARNING" for i in issues)

    invoice.validation_errors = [i.to_dict() for i in issues]
    if has_errors:
        invoice.validation_status = "ERROR"
        invoice.approved_for_export = False
    elif has_warnings:
        invoice.validation_status = "WARNING"
    else:
        invoice.validation_status = "VALID"
        invoice.approved_for_export = True

    invoice.gstr1_table = classify_gstr1_table(invoice, has_errors=has_errors)
    return invoice


def extract_invoice_month_key(invoice_date: str) -> str:
    """Return canonical YYYY-MM key from an invoice date, or '' if unparseable."""
    norm, ok = normalize_date_ddmmyyyy(invoice_date)
    if ok and len(norm) == 10:
        parts = norm.split("-")
        if len(parts) == 3:
            return f"{parts[2]}-{parts[1]}"
    return ""


def format_month_label(month_key: str) -> str:
    """Format canonical YYYY-MM as human label e.g. 'May 2026'."""
    if not month_key or "-" not in month_key:
        return "Unknown Month"
    try:
        dt = datetime.strptime(month_key, "%Y-%m")
        return dt.strftime("%b %Y")
    except ValueError:
        return month_key


def month_key_to_gstr1_fp(month_key: str) -> str:
    """Convert YYYY-MM -> MMYYYY for GST Offline Tool JSON."""
    parts = (month_key or "").split("-")
    if len(parts) == 2 and len(parts[0]) == 4 and len(parts[1]) == 2:
        return f"{parts[1]}{parts[0]}"
    return ""


def validate_summary_dict(raw: dict[str, Any]) -> list[str]:
    """Quick helper returning human-readable error strings."""
    return [f"[{e['severity']}] {e['message']}" for e in raw.get("validation_errors", [])]
