"""Logical Layer package for GSTR-1 & Tally Automated Pipeline."""

from .duplicate_detector import DuplicateIndex, detect_duplicate_against_pool
from .gst_validator import classify_gstr1_table, compute_gstin_check_char, validate_gstin, validate_invoice
from .gstr1_json_builder import build_gstr1_json, build_gstr1_json_string
from .ledger_mapper import SmartLedgerMapper
from .licensing import (
    NON_REPEAT_WINDOW,
    PLAN_SPECS,
    LicenseValidationResult,
    generate_unique_license_key,
    hash_password,
    mask_license_key,
    normalize_license_key,
    validate_license_key,
    verify_password,
)
from .models import InvoiceLineItem, InvoiceRecord, LedgerSuggestion, ValidationIssue
from .pdf_extractor import extract_invoice_from_text, extract_invoices_from_pdf
from .pipeline_service import PipelineService
from .tally_xml_builder import (
    build_tally_sales_xml,
    fetch_live_tally_companies,
    fetch_tally_ledger_names_only,
    parse_tally_active_company_xml,
    parse_tally_companies_xml,
    parse_tally_ledger_names_xml,
    push_xml_to_tally,
)

__all__ = [
    "InvoiceLineItem",
    "InvoiceRecord",
    "LedgerSuggestion",
    "ValidationIssue",
    "PipelineService",
    "SmartLedgerMapper",
    "LicenseValidationResult",
    "NON_REPEAT_WINDOW",
    "PLAN_SPECS",
    "generate_unique_license_key",
    "validate_license_key",
    "normalize_license_key",
    "mask_license_key",
    "hash_password",
    "verify_password",
    "DuplicateIndex",
    "extract_invoice_from_text",
    "validate_gstin",
    "compute_gstin_check_char",
    "validate_invoice",
    "classify_gstr1_table",
    "build_tally_sales_xml",
    "push_xml_to_tally",
    "build_gstr1_json",
    "build_gstr1_json_string",
]
