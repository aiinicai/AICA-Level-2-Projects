"""Domain models for the Logical Layer."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class InvoiceLineItem:
    description: str = ""
    hsn_sac: str = ""
    uqc: str = "NOS"
    quantity: float = 1.0
    unit_price: float = 0.0
    taxable_value: float = 0.0
    gst_rate: float = 18.0
    cgst_amount: float = 0.0
    sgst_amount: float = 0.0
    igst_amount: float = 0.0
    cess_amount: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationIssue:
    severity: str  # "ERROR" | "WARNING"
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LedgerSuggestion:
    party_ledger: str
    sales_ledger: str
    cgst_ledger: str | None = None
    sgst_ledger: str | None = None
    igst_ledger: str | None = None
    round_off_ledger: str = "Round Off"
    confidence: float = 0.85
    source: str = "AUTO_FUZZY"
    reasoning: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class InvoiceRecord:
    source_file: str
    source_path: str = ""
    page_number: int = 0
    raw_text: str = ""
    format_name: str = ""
    supplier_name: str = ""
    supplier_gstin: str | None = None
    supplier_state_code: str | None = None
    recipient_name: str = ""
    recipient_gstin: str | None = None
    invoice_number: str = ""
    invoice_date: str = ""
    place_of_supply_code: str = ""
    place_of_supply_name: str = ""
    supply_type: str = "INTRA"
    reverse_charge: bool = False
    invoice_type: str = "R"
    gstr1_table: str = "REVIEW_REQUIRED"
    taxable_value: float = 0.0
    cgst_rate: float = 0.0
    cgst_amount: float = 0.0
    sgst_rate: float = 0.0
    sgst_amount: float = 0.0
    igst_rate: float = 0.0
    igst_amount: float = 0.0
    cess_amount: float = 0.0
    round_off: float = 0.0
    invoice_total: float = 0.0
    extraction_method: str = "PYMUPDF_HEURISTIC"
    extraction_confidence: float = 0.0
    validation_status: str = "WARNING"
    validation_errors: list[dict[str, Any]] = field(default_factory=list)
    party_ledger: str = ""
    sales_ledger: str = ""
    cgst_ledger: str | None = None
    sgst_ledger: str | None = None
    igst_ledger: str | None = None
    round_off_ledger: str = "Round Off"
    approved_for_export: bool = False
    is_duplicate: bool = False
    duplicate_reason: str = ""
    duplicate_of_id: int | None = None
    duplicate_decision: str = "NONE"  # NONE | PENDING_REVIEW | CONSIDER | DO_NOT_CONSIDER
    line_items: list[InvoiceLineItem] = field(default_factory=list)
    id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["line_items"] = [
            item.to_dict() if isinstance(item, InvoiceLineItem) else item
            for item in self.line_items
        ]
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InvoiceRecord":
        raw_items = data.get("line_items", [])
        items = [
            item if isinstance(item, InvoiceLineItem) else InvoiceLineItem(
                description=str(item.get("description", "")),
                hsn_sac=str(item.get("hsn_sac", "")),
                uqc=str(item.get("uqc", "NOS")),
                quantity=float(item.get("quantity", 1.0)),
                unit_price=float(item.get("unit_price", 0.0)),
                taxable_value=float(item.get("taxable_value", 0.0)),
                gst_rate=float(item.get("gst_rate", 18.0)),
                cgst_amount=float(item.get("cgst_amount", 0.0)),
                sgst_amount=float(item.get("sgst_amount", 0.0)),
                igst_amount=float(item.get("igst_amount", 0.0)),
                cess_amount=float(item.get("cess_amount", 0.0)),
            )
            for item in raw_items
        ]
        return cls(
            id=data.get("id"),
            source_file=str(data.get("source_file", "")),
            source_path=str(data.get("source_path", "")),
            page_number=int(data.get("page_number", 0) or 0),
            raw_text=str(data.get("raw_text", "")),
            format_name=str(data.get("format_name", "")),
            supplier_name=str(data.get("supplier_name", "")),
            supplier_gstin=data.get("supplier_gstin"),
            supplier_state_code=data.get("supplier_state_code"),
            recipient_name=str(data.get("recipient_name", "")),
            recipient_gstin=data.get("recipient_gstin"),
            invoice_number=str(data.get("invoice_number", "")),
            invoice_date=str(data.get("invoice_date", "")),
            place_of_supply_code=str(data.get("place_of_supply_code", "")),
            place_of_supply_name=str(data.get("place_of_supply_name", "")),
            supply_type=str(data.get("supply_type", "INTRA")),
            reverse_charge=bool(data.get("reverse_charge", False)),
            invoice_type=str(data.get("invoice_type", "R")),
            gstr1_table=str(data.get("gstr1_table", "REVIEW_REQUIRED")),
            taxable_value=float(data.get("taxable_value", 0.0)),
            cgst_rate=float(data.get("cgst_rate", 0.0)),
            cgst_amount=float(data.get("cgst_amount", 0.0)),
            sgst_rate=float(data.get("sgst_rate", 0.0)),
            sgst_amount=float(data.get("sgst_amount", 0.0)),
            igst_rate=float(data.get("igst_rate", 0.0)),
            igst_amount=float(data.get("igst_amount", 0.0)),
            cess_amount=float(data.get("cess_amount", 0.0)),
            round_off=float(data.get("round_off", 0.0)),
            invoice_total=float(data.get("invoice_total", 0.0)),
            extraction_method=str(data.get("extraction_method", "PYMUPDF_HEURISTIC")),
            extraction_confidence=float(data.get("extraction_confidence", 0.0)),
            validation_status=str(data.get("validation_status", "WARNING")),
            validation_errors=list(data.get("validation_errors", [])),
            party_ledger=str(data.get("party_ledger", "")),
            sales_ledger=str(data.get("sales_ledger", "")),
            cgst_ledger=data.get("cgst_ledger"),
            sgst_ledger=data.get("sgst_ledger"),
            igst_ledger=data.get("igst_ledger"),
            round_off_ledger=str(data.get("round_off_ledger", "Round Off")),
            approved_for_export=bool(data.get("approved_for_export", False)),
            is_duplicate=bool(data.get("is_duplicate", False)),
            duplicate_reason=str(data.get("duplicate_reason", "")),
            duplicate_of_id=data.get("duplicate_of_id"),
            duplicate_decision=str(data.get("duplicate_decision", "NONE")),
            line_items=items,
        )
