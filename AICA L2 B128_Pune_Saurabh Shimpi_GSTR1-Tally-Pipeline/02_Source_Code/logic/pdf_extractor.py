"""Document Ingestion & Flexible Layout-Agnostic Extraction Layer.

Stage 1: PyMuPDF coordinate-sorted text + spatial blocks + bordered & borderless
         semantic table extraction + multi-page invoice splitting.
Stage 2: Flexible synonym/structure engine + Company/General rules + optional
         Gemini / Ollama structured JSON extraction.
"""

from __future__ import annotations

import base64
import copy
import json
import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Any

import pymupdf as fitz
import requests

from config import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_URL,
    INDIAN_STATE_CODES,
    get_prompt_text,
)
from .flexible_parser import (
    FIELD_SYNONYMS,
    clean_pos_lookup,
    extract_borderless_table_from_text,
    extract_flexible_table_from_page,
    extract_generic_line_items,
    extract_spatial_blocks_text,
    find_labeled_amount,
    find_labeled_text_value,
    normalize_invoice_date,
    parse_num,
    resolve_gstin_roles,
    synthesize_missing_taxes,
)
from .models import InvoiceLineItem, InvoiceRecord


def _parse_num(value: str) -> float:
    return parse_num(value)


def _strip_json_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_table_tax_columns_from_page(
    page: fitz.Page, fallback_text: str = ""
) -> dict[str, Any] | None:
    """Use flexible bordered + borderless semantic table detection on any PDF page."""
    return extract_flexible_table_from_page(page, fallback_text=fallback_text)


SUPPORTED_IMAGE_EXTENSIONS: set[str] = {
    ".png",
    ".jpg",
    ".jpeg",
    ".bmp",
    ".tif",
    ".tiff",
    ".webp",
}

def get_pdf_page_count(file_path: Path | str) -> int:
    path = Path(file_path)
    if not path.exists():
        return 0
    if path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS:
        return 1
    doc = fitz.open(str(path))
    try:
        return len(doc)
    finally:
        doc.close()


def render_document_preview_png(file_path: Path | str, page_number: int = 1, zoom: float = 2.0) -> bytes:
    """Render any PDF page or image file into PNG bytes for in-app visual preview."""
    path = Path(file_path)
    if not path.exists():
        return b""
    doc = fitz.open(str(path))
    try:
        if len(doc) == 0:
            return b""
        idx = max(0, min(len(doc) - 1, int(page_number or 1) - 1))
        page = doc[idx]
        mat = fitz.Matrix(zoom, zoom)
        return page.get_pixmap(matrix=mat, alpha=False).tobytes("png")
    finally:
        doc.close()


def extract_pdf_pages(
    pdf_path: Path | str,
    render_scanned_images: bool = False,
) -> list[tuple[int, str, bool, bytes | None, dict[str, Any] | None]]:
    """Extract per-page sorted text + geometric table data via PyMuPDF (supports PDFs & images)."""
    path = Path(pdf_path)
    if path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS:
        img_bytes = render_document_preview_png(path, page_number=1, zoom=1.5) if render_scanned_images else None
        return [(1, "", True, img_bytes, None)]

    doc = fitz.open(str(path))
    pages: list[tuple[int, str, bool, bytes | None, dict[str, Any] | None]] = []
    try:
        for idx, page in enumerate(doc, start=1):
            txt = (page.get_text("text", sort=True) or "").strip()
            if not txt:
                txt = (page.get_text("text") or "").strip()
            if len(txt) < 30:
                spatial = extract_spatial_blocks_text(page)
                if len(spatial) > len(txt):
                    txt = spatial
            has_images = bool(page.get_images())
            is_scanned = (len(txt) < 15) or (len(txt) < 80 and has_images)
            img_bytes = page.get_pixmap(dpi=220).tobytes("png") if (is_scanned and render_scanned_images) else None
            table_hint = None if is_scanned else _extract_table_tax_columns_from_page(page, fallback_text=txt)
            pages.append((idx, txt, is_scanned, img_bytes, table_hint))
        return pages
    finally:
        doc.close()


def merge_page_table_hints(table_hints: list[dict[str, Any] | None]) -> dict[str, Any] | None:
    """Combine geometric table extractions across all pages of a multi-page invoice."""
    valid = [t for t in table_hints if t and float(t.get("taxable_value", 0.0)) > 0]
    if not valid:
        return None
    if len(valid) == 1:
        return valid[0]

    all_items: list[dict[str, Any]] = []
    for t in valid:
        all_items.extend(list(t.get("line_items") or []))

    sum_item_tax = round(sum(float(it.get("taxable_value", 0.0)) for it in all_items), 2)
    last_tbl = valid[-1]
    last_taxable = float(last_tbl.get("taxable_value", 0.0))

    # If final page table contains the grand Total across all pages' items, keep it with all items;
    # otherwise sum per-page tables across all pages.
    if all_items and abs(last_taxable - sum_item_tax) <= 2.0:
        merged = dict(last_tbl)
        merged["line_items"] = all_items
        return merged

    total_taxable = round(sum(float(t.get("taxable_value", 0.0)) for t in valid), 2)
    total_cgst = round(sum(float(t.get("cgst_amount", 0.0)) for t in valid), 2)
    total_sgst = round(sum(float(t.get("sgst_amount", 0.0)) for t in valid), 2)
    total_igst = round(sum(float(t.get("igst_amount", 0.0)) for t in valid), 2)
    return {
        "taxable_value": total_taxable,
        "cgst_rate": float(last_tbl.get("cgst_rate", 0.0) or valid[0].get("cgst_rate", 0.0)),
        "cgst_amount": total_cgst,
        "sgst_rate": float(last_tbl.get("sgst_rate", 0.0) or valid[0].get("sgst_rate", 0.0)),
        "sgst_amount": total_sgst,
        "igst_rate": float(last_tbl.get("igst_rate", 0.0) or valid[0].get("igst_rate", 0.0)),
        "igst_amount": total_igst,
        "line_items": all_items,
    }


def _extract_page_inv_token(txt: str) -> str:
    val = find_labeled_text_value(
        txt or "",
        FIELD_SYNONYMS["invoice_number"],
        value_pattern=r"([A-Za-z0-9/\-_#]{2,})",
    ).upper()
    if val and val not in ("DATED", "DATE", "GSTIN", "GSTIN/UNIQUE", "UNIQUE", "NUMBER", "NO") and any(ch.isdigit() for ch in val):
        return val
    return ""


def _should_split_pages(
    pages: list[tuple[int, str, bool, bytes | None, dict[str, Any] | None]],
    company_format: dict[str, Any] | None,
) -> bool:
    """Detect whether a multi-page PDF contains separate Tax Invoices vs 1 multi-page invoice."""
    if len(pages) <= 1:
        return False
    rules = (company_format or {}).get("field_rules") or {}
    if rules.get("split_pages_as_invoices") is True:
        return True

    inv_pages = 0
    distinct_inv_nos: set[str] = set()
    for _, txt, _, _, _ in pages:
        has_hdr = bool(re.search(r"(?:TAX\s*INVOICE|BILL\s*OF\s*SUPPLY|CREDIT\s*NOTE|DEBIT\s*NOTE|\bINVOICE\b)", txt or "", re.IGNORECASE))
        inv_tok = _extract_page_inv_token(txt)
        if inv_tok:
            distinct_inv_nos.add(inv_tok)
        if has_hdr or inv_tok:
            inv_pages += 1

    if len(distinct_inv_nos) >= 2:
        return True
    if rules.get("split_pages_as_invoices") is False:
        return False
    return inv_pages >= 2 and all(
        re.search(r"(?:Total\s*invoice\s*value|Grand\s*Total|Invoice\s*Total|Amount\s*Payable|Net\s*Payable|\bTotal\b)", p[1] or "", re.IGNORECASE)
        for p in pages[:2]
    )


def _dict_to_invoice_record(
    payload: dict[str, Any],
    source_file: str,
    method: str,
    format_name: str = "",
    source_path: str = "",
    page_number: int = 0,
    raw_text: str = "",
) -> InvoiceRecord:
    line_items: list[InvoiceLineItem] = []
    for raw in payload.get("line_items", []) or []:
        line_items.append(
            InvoiceLineItem(
                description=str(raw.get("description", "")).strip(),
                hsn_sac=str(raw.get("hsn_sac", "")).strip(),
                uqc=str(raw.get("uqc", "NOS")).strip().upper() or "NOS",
                quantity=float(raw.get("quantity", 1.0) or 1.0),
                unit_price=float(raw.get("unit_price", 0.0) or 0.0),
                taxable_value=float(raw.get("taxable_value", 0.0) or 0.0),
                gst_rate=float(raw.get("gst_rate", 18.0) or 0.0),
                cgst_amount=float(raw.get("cgst_amount", 0.0) or 0.0),
                sgst_amount=float(raw.get("sgst_amount", 0.0) or 0.0),
                igst_amount=float(raw.get("igst_amount", 0.0) or 0.0),
                cess_amount=float(raw.get("cess_amount", 0.0) or 0.0),
            )
        )

    return InvoiceRecord(
        source_file=source_file,
        source_path=source_path,
        page_number=page_number,
        raw_text=raw_text,
        format_name=format_name,
        supplier_name=str(payload.get("supplier_name", "")).strip(),
        supplier_gstin=payload.get("supplier_gstin"),
        supplier_state_code=payload.get("supplier_state_code"),
        recipient_name=str(payload.get("recipient_name", "")).strip(),
        recipient_gstin=payload.get("recipient_gstin"),
        invoice_number=str(payload.get("invoice_number", "")).strip(),
        invoice_date=str(payload.get("invoice_date", "")).strip(),
        place_of_supply_code=str(payload.get("place_of_supply_code", "")).strip(),
        place_of_supply_name=str(payload.get("place_of_supply_name", "")).strip(),
        reverse_charge=bool(payload.get("reverse_charge", False)),
        invoice_type=str(payload.get("invoice_type", "R")).strip() or "R",
        taxable_value=float(payload.get("taxable_value", 0.0) or 0.0),
        cgst_rate=float(payload.get("cgst_rate", 0.0) or 0.0),
        cgst_amount=float(payload.get("cgst_amount", 0.0) or 0.0),
        sgst_rate=float(payload.get("sgst_rate", 0.0) or 0.0),
        sgst_amount=float(payload.get("sgst_amount", 0.0) or 0.0),
        igst_rate=float(payload.get("igst_rate", 0.0) or 0.0),
        igst_amount=float(payload.get("igst_amount", 0.0) or 0.0),
        cess_amount=float(payload.get("cess_amount", 0.0) or 0.0),
        round_off=float(payload.get("round_off", 0.0) or 0.0),
        invoice_total=float(payload.get("invoice_total", 0.0) or 0.0),
        extraction_method=method,
        extraction_confidence=float(payload.get("extraction_confidence", 0.85) or 0.85),
        line_items=line_items,
    )


def _format_hint_block(company_format: dict[str, Any] | None) -> str:
    if not company_format:
        return ""
    hint = (company_format.get("llm_format_hint") or "").strip()
    rules = company_format.get("field_rules") or {}
    parts = [f"Company Invoice Format: {company_format.get('format_name', '')}"]
    if hint:
        parts.append(f"Format Hint: {hint}")
    if rules:
        parts.append(f"Company Field Rules/Defaults: {json.dumps(rules, ensure_ascii=False)}")
    return "\n\n--- COMPANY FORMAT INSTRUCTIONS ---\n" + "\n".join(parts)


def _extract_with_gemini(
    raw_text: str,
    page_images: list[bytes],
    api_key: str,
    model: str = DEFAULT_GEMINI_MODEL,
    company_format: dict[str, Any] | None = None,
) -> dict[str, Any]:
    prompt_template = get_prompt_text("invoice_extraction_prompt.txt")
    prompt_full = f"{prompt_template}{_format_hint_block(company_format)}\n\n--- INVOICE TEXT ---\n{raw_text}"
    parts: list[dict[str, Any]] = [{"text": prompt_full}]
    for img_bytes in page_images:
        parts.append(
            {
                "inline_data": {
                    "mime_type": "image/png",
                    "data": base64.b64encode(img_bytes).decode("ascii"),
                }
            }
        )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    resp = requests.post(
        url,
        json={
            "contents": [{"parts": parts}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        },
        timeout=45,
    )
    resp.raise_for_status()
    data = resp.json()
    text_out = data["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(_strip_json_fences(text_out))


def _extract_with_ollama(
    raw_text: str,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    model: str = DEFAULT_OLLAMA_MODEL,
    company_format: dict[str, Any] | None = None,
) -> dict[str, Any]:
    prompt_template = get_prompt_text("invoice_extraction_prompt.txt")
    prompt_full = f"{prompt_template}{_format_hint_block(company_format)}\n\n--- INVOICE TEXT ---\n{raw_text}"
    resp = requests.post(
        f"{ollama_url.rstrip('/')}/api/generate",
        json={
            "model": model,
            "prompt": prompt_full,
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.1},
        },
        timeout=60,
    )
    resp.raise_for_status()
    raw_out = resp.json().get("response", "{}")
    return json.loads(_strip_json_fences(raw_out))


_GSTIN_CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_GSTIN_SHAPE_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def _gstin_checksum_valid(gstin: str) -> bool:
    if len(gstin) != 15 or not _GSTIN_SHAPE_RE.match(gstin):
        return False
    if gstin[:2] not in INDIAN_STATE_CODES:
        return False
    factor = 1
    total = 0
    for ch in gstin[:14]:
        cp = _GSTIN_CHARSET.index(ch)
        d = factor * cp
        factor = 2 if factor == 1 else 1
        d = (d // 36) + (d % 36)
        total += d
    return gstin[14] == _GSTIN_CHARSET[(36 - (total % 36)) % 36]


def _repair_ocr_gstin(raw: str) -> str | None:
    """Repair common OCR character swaps (I<->1, O<->0, I<->T, Z<->2) verified by Mod-36 checksum."""
    g = (raw or "").strip().upper()
    if len(g) != 15:
        return None
    if _gstin_checksum_valid(g):
        return g

    chars = list(g)
    # Deterministic per-position structural coercion first (PAN letters vs digits, pos 12 '1' vs 'I', pos 13 'Z')
    digit_swaps = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8", "G": "6"}
    alpha_swaps = {"0": "O", "1": "I", "2": "Z", "5": "S", "8": "B"}
    for idx in (0, 1, 7, 8, 9, 10):
        if chars[idx] in digit_swaps:
            chars[idx] = digit_swaps[chars[idx]]
    for idx in (2, 3, 4, 5, 6, 11):
        if chars[idx] in alpha_swaps:
            chars[idx] = alpha_swaps[chars[idx]]
    if chars[12] in ("I", "L"):
        chars[12] = "1"
    if chars[13] in ("2",):
        chars[13] = "Z"

    base = "".join(chars)
    if _gstin_checksum_valid(base):
        return base

    # Try single-character OCR swaps verified strictly by Mod-36 check digit (including 15th check char)
    confusions = {
        "I": ("1", "T", "L"),
        "1": ("I", "T"),
        "L": ("1", "I"),
        "O": ("0",),
        "0": ("O",),
        "T": ("I",),
        "Z": ("2",),
        "2": ("Z",),
        "S": ("5",),
        "5": ("S",),
        "B": ("8",),
        "8": ("B",),
    }
    for pos in range(15):
        for alt in confusions.get(base[pos], ()):
            cand = base[:pos] + alt + base[pos + 1:]
            if _gstin_checksum_valid(cand):
                return cand
    return None


@lru_cache(maxsize=512)
def _compile_regex(pattern: str, flags: int) -> re.Pattern[str] | None:
    try:
        return re.compile(pattern, flags)
    except re.error:
        return None


def _safe_regex_search(pattern: str, text: str, flags: int = re.IGNORECASE | re.MULTILINE) -> re.Match[str] | None:
    pat = (pattern or "").strip()
    if not pat:
        return None
    compiled = _compile_regex(pat, flags)
    return compiled.search(text) if compiled is not None else None


def extract_invoice_from_text(
    raw_text: str,
    source_file: str,
    company_format: dict[str, Any] | None = None,
    table_hint: dict[str, Any] | None = None,
    allow_ocr_repair: bool = False,
) -> dict[str, Any]:
    """Layout-agnostic Indian GST invoice parser combining spatial table detection,
    data-driven field synonym resolution, generic line-item parsing, and optional
    company/general regex overrides.
    """
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    joined = "\n".join(lines)
    rules: dict[str, Any] = (company_format or {}).get("field_rules") or {}

    def _synonyms_for(field: str) -> tuple[str, ...]:
        extra = rules.get("custom_synonyms", {}).get(field, ()) if isinstance(rules.get("custom_synonyms"), dict) else ()
        base = FIELD_SYNONYMS.get(field, ())
        return tuple(extra) + base

    # 1. Role-aware GSTIN detection (Supplier vs Recipient) with Mod-36 OCR self-repair
    gstin_candidates = re.findall(r"\b([0-9]{2}[A-Z0-9]{13})\b", joined.upper())
    filtered_gstins: list[str] = []
    for g in gstin_candidates:
        repaired = _repair_ocr_gstin(g)
        cand = repaired or (g if (g[2:7].isalpha() and g[7:11].isdigit()) else None)
        if cand and cand not in filtered_gstins:
            filtered_gstins.append(cand)

    supplier_gstin, recipient_gstin = resolve_gstin_roles(joined, filtered_gstins)

    if rules.get("recipient_gstin_regex"):
        m_rg = _safe_regex_search(str(rules["recipient_gstin_regex"]), joined, re.IGNORECASE | re.DOTALL)
        if m_rg:
            val = m_rg.group(1).strip().upper()
            recipient_gstin = None if val in ("UNREGISTERED", "URP", "NONE", "N/A") else val

    if re.search(r"(?:Buyer|Recipient|Bill\s*To).*?Unregistered", joined, re.IGNORECASE | re.DOTALL):
        recipient_gstin = None

    # 2. Supplier Name (Rule override -> Section/Label synonyms -> First clean entity line)
    supplier_name = ""
    m_sup = _safe_regex_search(str(rules.get("supplier_name_regex", "")), joined)
    if m_sup:
        supplier_name = m_sup.group(1).strip()
    if not supplier_name:
        m_sup2 = re.search(r"Details\s*of\s*Supplier.*?\nName[ \t]+([^\n(]+)", joined, re.IGNORECASE | re.DOTALL)
        if m_sup2:
            supplier_name = m_sup2.group(1).strip()
    if not supplier_name:
        supplier_name = find_labeled_text_value(
            joined,
            _synonyms_for("supplier_name"),
            value_pattern=r"([^\n(]{3,90})",
            max_lines_ahead=2,
        )
        if re.search(r"^(?:of\s*Service|DUPLICATE|ORIGINAL)", supplier_name, re.IGNORECASE):
            supplier_name = ""
    if not supplier_name:
        for ln in lines[:8]:
            if not re.search(r"^(TAX\s*INVOICE|INVOICE|BILL|CREDIT|DEBIT|GSTIN|PAN|MF$|MBKv|\[?See\s+Rule|ORIGINAL|DUPLICATE)", ln, re.IGNORECASE):
                cleaned_sup = re.sub(r"\s{2,}(?:Invoice\s*No\.?|Bill\s*No\.?|Dated|Date).*$", "", ln, flags=re.IGNORECASE).strip()
                if cleaned_sup and len(cleaned_sup) >= 3 and not re.fullmatch(r"[:\-\d./\s]+", cleaned_sup):
                    supplier_name = cleaned_sup
                    break

    # 3. Recipient Name (Rule override -> Recipient block/labels -> Contextual line near Recipient GSTIN)
    recipient_name = ""
    rec_rx = str(rules.get("recipient_name_regex", ""))
    rec_flags = re.IGNORECASE | re.DOTALL if "\\n" in rec_rx else re.IGNORECASE
    m_rec = _safe_regex_search(rec_rx, joined, rec_flags)
    if m_rec:
        raw_rec = m_rec.group(1).splitlines()[0].strip()
        recipient_name = raw_rec
    if not recipient_name:
        m_rec2 = re.search(r"Details\s*of\s*Recipient.*?\nName[ \t]+([^\n]+)", joined, re.IGNORECASE | re.DOTALL)
        if m_rec2:
            recipient_name = m_rec2.group(1).strip()
    if not recipient_name:
        m_rec3 = re.search(r"^(?:Buyer|Bill\s*To|Billed\s*To|Consignee)\b[^\n]*\n([^\n]+)", joined, re.IGNORECASE | re.MULTILINE)
        if m_rec3:
            cand_rec = m_rec3.group(1).strip()
            if not re.search(r"^(?:GSTIN|PAN|State|Address)\b", cand_rec, re.IGNORECASE):
                recipient_name = cand_rec
    if not recipient_name:
        recipient_name = find_labeled_text_value(
            joined,
            _synonyms_for("recipient_name"),
            value_pattern=r"([^\n]{3,90})",
            max_lines_ahead=2,
        )
        if re.search(r"^\(?(?:Billed\s*to|Unregistered|GSTIN|Address)\b", recipient_name, re.IGNORECASE):
            recipient_name = ""
    if not recipient_name:
        m_arn = re.search(r"Distributor\s*Code\s*[:\-]\s*[^\n]+\n([^\n]+)", joined, re.IGNORECASE)
        if m_arn:
            cand = m_arn.group(1).strip()
            if not re.search(r"(?:IN[- ]?VOICE|TAX\s*INV|^SI\.|^GSTIN|^PAN|Invoice\s*(?:Date|No))", cand, re.IGNORECASE):
                recipient_name = cand
    if not recipient_name and recipient_gstin:
        # Generic context rule: pick nearest non-label organization line above recipient GSTIN
        for idx, ln in enumerate(lines):
            if recipient_gstin in ln.upper():
                for back in range(1, min(6, idx + 1)):
                    cand = lines[idx - back].strip()
                    if (
                        len(cand) >= 3
                        and not re.search(r"^(TAX\s*INVOICE|INVOICE|GSTIN|PAN|State|Code|Address|One World|Tower|Maharashtra|Original)", cand, re.IGNORECASE)
                        and not re.fullmatch(r"[:\-\d./\s]+", cand)
                        and (not supplier_name or cand.lower() != supplier_name.lower())
                    ):
                        recipient_name = cand
                        break
                break
    recipient_name = re.sub(r"\s*\(Unregistered.*?\)", "", recipient_name, flags=re.IGNORECASE).strip()
    recipient_name = re.sub(r"\s{2,}(?:Buyer's|Despatch|Delivery|Dated|Invoice|Bill).*$", "", recipient_name, flags=re.IGNORECASE).strip()
    recipient_name = re.sub(r"\s+GSTIN\s*[:\-].*$", "", recipient_name, flags=re.IGNORECASE).strip()

    # 4. Invoice Number (Rule override -> Label synonyms inline/stacked -> Split column header)
    inv_no = ""
    _inv_skip = {
        "DATED", "DATE", "GSTIN", "GSTIN/UNIQUE", "UNIQUE", "NUMBER", "NO", "INVOICE", "TAX",
    }
    m_inv = _safe_regex_search(str(rules.get("invoice_number_regex", "")), joined)
    if m_inv:
        cand_inv = m_inv.group(1).strip()
        if cand_inv.upper() not in _inv_skip and not cand_inv.upper().startswith("GSTIN"):
            inv_no = cand_inv
    if not inv_no:
        # Strict inline match across all invoice number synonyms
        for lbl in _synonyms_for("invoice_number"):
            esc = re.escape(lbl).replace(r"\ ", r"\s*")
            m_lbl = re.search(rf"\b{esc}[ \t]*[:\-=]?[ \t]*([A-Za-z0-9/\-_#]{{2,}})", joined, re.IGNORECASE)
            if m_lbl:
                cand_inv = m_lbl.group(1).strip()
                if (
                    cand_inv.upper() not in _inv_skip
                    and not cand_inv.upper().startswith("GSTIN")
                    and (any(ch.isdigit() for ch in cand_inv) or "/" in cand_inv or "-" in cand_inv)
                ):
                    inv_no = cand_inv
                    break
    if not inv_no:
        # Split tabular header ("Invoice No.   Dated\nINV-01   18-12-2026")
        m_split_inv = re.search(
            r"(?:Invoice|Bill|Doc(?:ument)?|Voucher)\s*(?:No\.?|#)\s+(?:Dated|Date)\s*\n[^\n]*?\b([A-Za-z0-9]{1,10}[-/][A-Za-z0-9/\-_]+)",
            joined,
            re.IGNORECASE,
        )
        if m_split_inv:
            inv_no = m_split_inv.group(1).strip()
    if not inv_no:
        # Stacked vertical key/value columns ("Invoice No\nInvoice Date\nBSM/26-27/E/1")
        for idx, ln in enumerate(lines):
            if re.search(r"\b(?:Invoice|Bill|Voucher|Document)\s*(?:No\.?|Number|#)\b", ln, re.IGNORECASE):
                for probe in lines[idx + 1 : idx + 7]:
                    cand_v = probe.lstrip(": ").strip()
                    if (
                        not cand_v
                        or len(cand_v) == 15
                        or re.match(r"^[A-Z]{5}[0-9]{4}[A-Z]$", cand_v)
                        or re.match(r"^[A-Za-z]+\s+\d{1,2}[,\.]\s*\d{4}$", cand_v)
                        or re.match(r"^\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4}$", cand_v)
                    ):
                        continue
                    cleaned_v = re.sub(r"[^A-Za-z0-9/\-_]", "", cand_v)
                    if cleaned_v and any(ch.isdigit() for ch in cleaned_v) and cleaned_v.upper() not in _inv_skip:
                        inv_no = cleaned_v
                        break
                if inv_no:
                    break
    if not inv_no:
        m_mbk_inv = re.search(r"\b([A-Z]{2,6}/\d{2}-\d{2}/[A-Z0-9]+/\d+)\b", joined)
        if m_mbk_inv:
            inv_no = m_mbk_inv.group(1).strip()

    # 5. Invoice Date (Normalized across DD-MM-YYYY, ISO YYYY-MM-DD, DD-MMM-YYYY, Month DD, YYYY)
    inv_date = ""
    _date_token = (
        r"([A-Za-z]{3,9}\s+\d{1,2}[,\.]\s*\d{4}"
        r"|\d{4}[-/\.]\d{1,2}[-/\.]\d{1,2}"
        r"|\d{1,2}[-/\.\s]+[A-Za-z]{3,9}[-/\.\s]+\d{2,4}"
        r"|\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4})"
    )
    m_dt = _safe_regex_search(str(rules.get("invoice_date_regex", "")), joined)
    if m_dt:
        inv_date = normalize_invoice_date(m_dt.group(1).strip())
    if not inv_date:
        raw_dt = find_labeled_text_value(joined, _synonyms_for("invoice_date"), value_pattern=_date_token, max_lines_ahead=4)
        if raw_dt:
            inv_date = normalize_invoice_date(raw_dt)
    if not inv_date:
        m_split_dt = re.search(rf"\b(?:Dated|Invoice\s*Date|Date)\s*\n[^\n]*?\b{_date_token}", joined, re.IGNORECASE)
        if m_split_dt:
            inv_date = normalize_invoice_date(m_split_dt.group(1).strip())
    if not inv_date:
        m_fallback_dt = re.search(
            r"\b((?:January|February|March|April|May|June|July|August|September|October|November|December|"
            r"Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\s+\d{1,2}[,\.]\s*\d{4})\b",
            joined,
            re.IGNORECASE,
        )
        if m_fallback_dt:
            inv_date = normalize_invoice_date(m_fallback_dt.group(1).strip())
    if not inv_date:
        m_iso_or_dmy = re.search(r"\b(\d{4}-\d{2}-\d{2}|\d{2}[-/\.]\d{2}[-/\.]\d{4})\b", joined)
        if m_iso_or_dmy:
            inv_date = normalize_invoice_date(m_iso_or_dmy.group(1).strip())

    # 6. Place of Supply
    pos_code = ""
    pos_name = ""
    m_pos = _safe_regex_search(str(rules.get("place_of_supply_regex", "")), joined)
    if m_pos:
        for g in [x for x in m_pos.groups() if x]:
            if g.strip().isdigit() and len(g.strip()) == 2:
                pos_code = g.strip()
            else:
                pos_name = g.strip()
    if not pos_code and not pos_name:
        pos_code, pos_name = clean_pos_lookup(joined)
    if not pos_code and pos_name:
        for code, name in INDIAN_STATE_CODES.items():
            if name.lower() in pos_name.lower() or pos_name.lower() in name.lower():
                pos_code = code
                break
    if not pos_code and recipient_gstin and recipient_gstin[:2] in INDIAN_STATE_CODES:
        pos_code = recipient_gstin[:2]
        pos_name = INDIAN_STATE_CODES[pos_code]

    # 7. Flexible Amounts & Separate Tax Extraction (Bordered/Borderless Tables -> Rows -> Synonyms -> Format Rules)
    def find_custom_amount(custom_key: str) -> float | None:
        custom_pat = str(rules.get(custom_key, "")).strip()
        if not custom_pat:
            return None
        m_custom = _safe_regex_search(custom_pat, joined, re.IGNORECASE | re.MULTILINE | re.DOTALL)
        return _parse_num(m_custom.group(1)) if m_custom else None

    if table_hint is None:
        table_hint = extract_borderless_table_from_text(raw_text)

    taxable_val = 0.0
    cgst_rate = 0.0
    cgst_amt = 0.0
    sgst_rate = 0.0
    sgst_amt = 0.0
    igst_rate = 0.0
    igst_amt = 0.0
    table_items: list[dict[str, Any]] = []

    if table_hint and table_hint.get("taxable_value", 0) > 0:
        taxable_val = float(table_hint["taxable_value"])
        cgst_rate = float(table_hint.get("cgst_rate", 0.0))
        cgst_amt = float(table_hint.get("cgst_amount", 0.0))
        sgst_rate = float(table_hint.get("sgst_rate", 0.0))
        sgst_amt = float(table_hint.get("sgst_amount", 0.0))
        igst_rate = float(table_hint.get("igst_rate", 0.0))
        igst_amt = float(table_hint.get("igst_amount", 0.0))
        table_items = list(table_hint.get("line_items") or [])

    # Priority B: Full 8-value SAC/HSN tax row (across single or multiple lines)
    if taxable_val == 0.0:
        m_full_row = re.search(
            r"\b(\d{4,8})\s+([\d,]+(?:\.\d{1,2})?)\s+"
            r"(\d+(?:\.\d{1,2})?%?)\s+([\d,]+(?:\.\d{1,2})?)\s+"
            r"(\d+(?:\.\d{1,2})?%?)\s+([\d,]+(?:\.\d{1,2})?)\s+"
            r"(\d+(?:\.\d{1,2})?%?)\s+([\d,]+(?:\.\d{1,2})?)\b",
            joined,
            re.IGNORECASE | re.DOTALL,
        )
        if m_full_row:
            taxable_val = _parse_num(m_full_row.group(2))
            cgst_rate = _parse_num(m_full_row.group(3))
            cgst_amt = _parse_num(m_full_row.group(4))
            sgst_rate = _parse_num(m_full_row.group(5))
            sgst_amt = _parse_num(m_full_row.group(6))
            igst_rate = _parse_num(m_full_row.group(7))
            igst_amt = _parse_num(m_full_row.group(8))

    # Priority C1: Central Tax + State Tax HSN summary ("Total  24,750.00  2,227.50  2,227.50  4,455.00")
    if (taxable_val == 0.0 or (cgst_amt == 0.0 and sgst_amt == 0.0 and igst_amt == 0.0)) and re.search(
        r"Central\s*Tax\s+State\s*Tax", joined, re.IGNORECASE
    ):
        m_tally_tot = re.search(
            r"\bTotal\s+([\d,]+(?:\.\d{1,2})?)\s+([\d,]+(?:\.\d{1,2})?)\s+([\d,]+(?:\.\d{1,2})?)\s+([\d,]+(?:\.\d{1,2})?)\b",
            joined,
            re.IGNORECASE,
        )
        if m_tally_tot:
            taxable_val = taxable_val or _parse_num(m_tally_tot.group(1))
            cgst_amt = _parse_num(m_tally_tot.group(2))
            sgst_amt = _parse_num(m_tally_tot.group(3))
            igst_amt = 0.0

    # Priority C2: Standard Total summary row: Total <Taxable> <CGST Amt> <SGST Amt> <IGST Amt>
    if taxable_val == 0.0:
        m_tot_row = re.search(
            r"\bTotal\b\s+([\d,]+(?:\.\d{1,2})?)\s+([\d,]+(?:\.\d{1,2})?)\s+([\d,]+(?:\.\d{1,2})?)\s+([\d,]+(?:\.\d{1,2})?)\b",
            joined,
            re.IGNORECASE | re.DOTALL,
        )
        if m_tot_row:
            taxable_val = _parse_num(m_tot_row.group(1))
            cgst_amt = _parse_num(m_tot_row.group(2))
            sgst_amt = _parse_num(m_tot_row.group(3))
            igst_amt = _parse_num(m_tot_row.group(4))

    # Priority D: Flexible synonym lookup + explicit custom Format Rule overrides
    c_taxable = find_custom_amount("taxable_value_regex")
    if c_taxable is not None:
        taxable_val = c_taxable
    elif taxable_val == 0.0:
        taxable_val = find_labeled_amount(joined, _synonyms_for("taxable_value"))

    c_cgst = find_custom_amount("cgst_regex")
    if c_cgst is not None:
        cgst_amt = c_cgst
    elif cgst_amt == 0.0 and igst_amt == 0.0:
        cgst_amt = find_labeled_amount(joined, _synonyms_for("cgst_amount"))

    c_sgst = find_custom_amount("sgst_regex")
    if c_sgst is not None:
        sgst_amt = c_sgst
    elif sgst_amt == 0.0 and igst_amt == 0.0:
        sgst_amt = find_labeled_amount(joined, _synonyms_for("sgst_amount"))

    c_igst = find_custom_amount("igst_regex")
    if c_igst is not None:
        igst_amt = c_igst
    elif igst_amt == 0.0 and cgst_amt == 0.0 and sgst_amt == 0.0:
        igst_amt = find_labeled_amount(joined, _synonyms_for("igst_amount"))

    c_cess = find_custom_amount("cess_regex")
    cess_amt = c_cess if c_cess is not None else find_labeled_amount(joined, _synonyms_for("cess_amount"))
    round_off = find_labeled_amount(joined, _synonyms_for("round_off"))

    c_total = find_custom_amount("invoice_total_regex")
    if c_total is not None:
        invoice_total = c_total
    else:
        invoice_total = find_labeled_amount(joined, _synonyms_for("invoice_total"))
        if invoice_total == 0.0:
            m_vert_tot = re.search(
                r"(?:Total\s*(?:invoice\s*value|Amount|Payable)(?:[^\n]*\n){1,5}?|^[Tt]?otal\b\s*\n\s*|HSN\s*\n\s*\d{4,8}\s*\n\s*)([\d,]+\.\d{1,2})\b",
                joined,
                re.IGNORECASE | re.MULTILINE,
            )
            if m_vert_tot:
                invoice_total = _parse_num(m_vert_tot.group(1))
        if invoice_total == 0.0:
            m_rupee_tot = re.search(r"\bTotal\s*(?:₹|Rs\.?|INR)\s*([\d,]+\.\d{1,2}|[\d,]+)", joined, re.IGNORECASE)
            if m_rupee_tot:
                invoice_total = _parse_num(m_rupee_tot.group(1))

    if taxable_val == 0.0:
        m_vert_tax = re.search(
            r"(?:Taxable\s*(?:Value|Amount)|Sub\s*Total)[ \t]*[:\-]?(?:[ \t]*|\s*\n\s*(?:[\d,]+\.?\s*\n\s*)?)([\d,]+\.\d{1,2}|[\d,]+)",
            joined,
            re.IGNORECASE,
        )
        if m_vert_tax:
            taxable_val = _parse_num(m_vert_tax.group(1))

    is_inter_supply = bool(
        (supplier_gstin and pos_code and supplier_gstin[:2] != pos_code)
        or (supplier_gstin and recipient_gstin and supplier_gstin[:2] != recipient_gstin[:2])
        or (igst_amt > 0 and cgst_amt == 0 and sgst_amt == 0)
    )

    if allow_ocr_repair and invoice_total > 0:
        is_18_hint = bool(re.search(r"(?:9971\d*|Rate\s*\n?\s*9\b|18\s*%)", joined, re.IGNORECASE))
        if taxable_val == 0.0 and is_18_hint:
            taxable_val = round(invoice_total / 1.18, 2)
        elif taxable_val > 0 and is_18_hint:
            implied_18 = round(invoice_total / 1.18, 2)
            if abs(implied_18 - taxable_val) <= 0.25 and abs(round(taxable_val * 1.18, 2) - invoice_total) > 0.05:
                taxable_val = implied_18

    (
        taxable_val,
        cgst_rate,
        cgst_amt,
        sgst_rate,
        sgst_amt,
        igst_rate,
        igst_amt,
        invoice_total,
    ) = synthesize_missing_taxes(
        taxable_val,
        cgst_amt,
        sgst_amt,
        igst_amt,
        cess_amt,
        round_off,
        invoice_total,
        is_inter_supply,
    )

    # 8. Flexible Line Items (Custom Format Regex -> Geometric/Borderless Table -> Generic Line Patterns -> Summary Fallback)
    line_items: list[dict[str, Any]] = []
    custom_line_regex = (company_format or {}).get("line_item_regex", "").strip()
    if custom_line_regex:
        try:
            compiled = re.compile(custom_line_regex, re.IGNORECASE)
            for ln in lines:
                m_c = compiled.match(ln)
                if m_c:
                    gd = m_c.groupdict()
                    item_taxable = _parse_num(gd.get("taxable", "0"))
                    item_rate = _parse_num(gd.get("rate", str(rules.get("default_gst_rate", "18"))))
                    item_tax = _parse_num(gd.get("tax", "0")) or round(item_taxable * item_rate / 100.0, 2)
                    line_items.append(
                        {
                            "description": (gd.get("description") or "Item").strip(),
                            "hsn_sac": (gd.get("hsn") or str(rules.get("default_hsn", "9983"))).strip(),
                            "uqc": (gd.get("uqc") or str(rules.get("default_uqc", "NOS"))).strip().upper(),
                            "quantity": _parse_num(gd.get("qty", "1")) or 1.0,
                            "unit_price": _parse_num(gd.get("price", "0")) or item_taxable,
                            "taxable_value": item_taxable,
                            "gst_rate": item_rate,
                            "cgst_amount": 0.0 if is_inter_supply else round(item_tax / 2.0, 2),
                            "sgst_amount": 0.0 if is_inter_supply else round(item_tax / 2.0, 2),
                            "igst_amount": item_tax if is_inter_supply else 0.0,
                            "cess_amount": 0.0,
                        }
                    )
        except re.error:
            pass

    if not line_items and table_items:
        # Align table-level item tax splits with resolved CGST/SGST/IGST if table had only Taxable/Amount
        line_items = table_items
        if len(line_items) == 1 and taxable_val > 0 and (
            line_items[0]["cgst_amount"] + line_items[0]["sgst_amount"] + line_items[0]["igst_amount"] == 0.0
        ) and (cgst_amt + sgst_amt + igst_amt > 0):
            line_items[0]["cgst_amount"] = cgst_amt
            line_items[0]["sgst_amount"] = sgst_amt
            line_items[0]["igst_amount"] = igst_amt
            eff = cgst_rate + sgst_rate + igst_rate
            if eff > 0:
                line_items[0]["gst_rate"] = round(eff, 2)

    default_rate_val = _parse_num(str(rules.get("default_gst_rate", ""))) or round(cgst_rate + sgst_rate + igst_rate, 1) or 18.0
    generic_items = extract_generic_line_items(lines, is_inter=is_inter_supply, default_rate=default_rate_val)
    if len(generic_items) > len(line_items):
        line_items = generic_items

    if not line_items and taxable_val > 0:
        sac_match = re.search(r"\b(99\d{2,4}|\d{6,8})\b(?=\s+[\d,.]+)", joined)
        if not sac_match:
            sac_match = re.search(r"(?:HSN|SAC)(?:/SAC)?\s*[:\-]?\s*(\d{4,8})", joined, re.IGNORECASE)
        rate_match = re.search(r"(?:GST\s*Rate|@)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*%", joined, re.IGNORECASE)
        rate = _parse_num(rate_match.group(1)) if rate_match else default_rate_val
        if not rate_match and taxable_val > 0 and (cgst_amt + sgst_amt + igst_amt) > 0:
            rate = round(((cgst_amt + sgst_amt + igst_amt) / taxable_val) * 100, 1)

        # Generic particulars lookup: pick descriptive line between Particulars/Description header and tax summary
        item_desc = ""
        m_part = re.search(
            r"(?:Description\s*of\s*(?:Goods|Services)|Particulars|Service\s*Description)\b[^\n]*\n([^\n]{4,120})",
            joined,
            re.IGNORECASE,
        )
        if m_part and not re.search(r"^(?:HSN|SAC|Qty|Rate|Taxable|Amount)", m_part.group(1).strip(), re.IGNORECASE):
            item_desc = re.sub(r"\s+", " ", m_part.group(1)).strip()[:120]
        if not item_desc:
            m_comm = re.search(
                r"((?:Distribution\s*Commission|SIF\s*Brokerage|Brokerage\s*paid|Consulting|Advisory|Professional|Software|AMC)[^\n]*)",
                joined,
                re.IGNORECASE,
            )
            item_desc = re.sub(r"\s+", " ", m_comm.group(1)).strip()[:120] if m_comm else "Goods / Services as per Tax Invoice"

        inferred_hsn = sac_match.group(1) if sac_match else str(rules.get("default_hsn", "9983"))
        line_items.append(
            {
                "description": item_desc,
                "hsn_sac": inferred_hsn,
                "uqc": str(rules.get("default_uqc", "SER" if str(inferred_hsn).startswith("99") else "NOS")).upper(),
                "quantity": 1.0,
                "unit_price": taxable_val,
                "taxable_value": taxable_val,
                "gst_rate": rate,
                "cgst_amount": cgst_amt,
                "sgst_amount": sgst_amt,
                "igst_amount": igst_amt,
                "cess_amount": cess_amt,
            }
        )

    # Apply explicit Format defaults when fields on extracted line items are missing or overridden
    if rules.get("default_hsn"):
        for li in line_items:
            if not li.get("hsn_sac") or rules.get("force_defaults"):
                li["hsn_sac"] = str(rules["default_hsn"]).strip()
    if rules.get("default_uqc"):
        for li in line_items:
            if not li.get("uqc") or rules.get("force_defaults"):
                li["uqc"] = str(rules["default_uqc"]).strip().upper()
    if rules.get("default_gst_rate"):
        for li in line_items:
            if not li.get("gst_rate") or rules.get("force_defaults"):
                li["gst_rate"] = _parse_num(str(rules["default_gst_rate"]))

    confidence = 0.95 if (inv_no and inv_date and taxable_val > 0 and invoice_total > 0 and line_items) else 0.62

    return {
        "supplier_name": supplier_name,
        "supplier_gstin": supplier_gstin,
        "supplier_state_code": supplier_gstin[:2] if supplier_gstin else None,
        "recipient_name": recipient_name or "Walk-in / Cash Customer",
        "recipient_gstin": recipient_gstin,
        "invoice_number": inv_no,
        "invoice_date": inv_date,
        "place_of_supply_code": pos_code,
        "place_of_supply_name": pos_name,
        "reverse_charge": bool(
            re.search(r"(?:Reverse\s*Charge(?:\s*Yes/No)?|Amount\s*of\s*Tax\s*subject\s*to\s*Reverse\s*Charge)\s*[:\-]?\s*Yes", joined, re.IGNORECASE)
        ),
        "invoice_type": "R",
        "taxable_value": taxable_val,
        "cgst_rate": cgst_rate,
        "cgst_amount": cgst_amt,
        "sgst_rate": sgst_rate,
        "sgst_amount": sgst_amt,
        "igst_rate": igst_rate,
        "igst_amount": igst_amt,
        "cess_amount": cess_amt,
        "round_off": round_off,
        "invoice_total": invoice_total,
        "extraction_confidence": confidence,
        "line_items": line_items,
    }


FORMAT_FUZZY_THRESHOLD: float = 0.90

_STOP_WORDS = {
    "general",
    "standard",
    "tax",
    "invoice",
    "invoices",
    "pdf",
    "pdfs",
    "auto",
    "format",
    "rule",
    "bill",
    "all",
    "gst",
    "the",
    "and",
    "for",
    "with",
    "sac",
    "hsn",
}

_FORMAT_REGEX_KEYS = (
    "invoice_number_regex",
    "invoice_date_regex",
    "recipient_name_regex",
    "recipient_gstin_regex",
    "place_of_supply_regex",
    "taxable_value_regex",
    "cgst_regex",
    "sgst_regex",
    "igst_regex",
    "invoice_total_regex",
)


def _clean_match_phrase(s: str) -> str:
    clean = re.sub(r"[^a-z0-9\s]", " ", (s or "").lower()).strip()
    return re.sub(r"\s+", " ", clean)


def _build_format_text_ctx(raw_text: str) -> dict[str, Any]:
    text = raw_text or ""
    low = text.lower()
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    clean_lines = [c for c in (_clean_match_phrase(ln) for ln in raw_lines[:35]) if c]
    words_in_text = list(dict.fromkeys(re.findall(r"[a-z0-9]{3,}", low[:1200])))
    return {
        "text": text,
        "low": low,
        "clean_lines": clean_lines,
        "words_in_text": words_in_text,
    }


def _fuzzy_line_match_score(
    needle: str,
    raw_lines: list[str],
    clean_lines: list[str] | None = None,
) -> float:
    """Compute highest SequenceMatcher ratio of a phrase against invoice lines."""
    clean_needle = _clean_match_phrase(needle)
    if len(clean_needle) < 4:
        return 0.0
    targets = clean_lines if clean_lines is not None else [
        c for c in (_clean_match_phrase(ln) for ln in raw_lines[:35]) if c
    ]
    best = 0.0
    nlen = len(clean_needle)
    for clean_ln in targets:
        if clean_needle in clean_ln or clean_ln in clean_needle:
            return 1.0
        llen = len(clean_ln)
        if best > 0.0 and (2 * min(nlen, llen)) / (nlen + llen) <= best:
            continue
        r = SequenceMatcher(None, clean_needle, clean_ln).ratio()
        if r > best:
            best = r
    return best


def _count_format_regex_matches(text: str, company_format: dict[str, Any]) -> tuple[int, int]:
    rules = (company_format or {}).get("field_rules") or {}
    defined_rules = 0
    matched_rules = 0
    for rk in _FORMAT_REGEX_KEYS:
        pat = str(rules.get(rk) or "").strip()
        if pat:
            defined_rules += 1
            if _safe_regex_search(pat, text, re.IGNORECASE | re.DOTALL):
                matched_rules += 1
    line_rx = str(company_format.get("line_item_regex") or "").strip()
    if line_rx:
        defined_rules += 1
        if _safe_regex_search(line_rx, text, re.IGNORECASE | re.MULTILINE):
            matched_rules += 1
    return matched_rules, defined_rules


def _format_modifies_extraction(company_format: dict[str, Any]) -> bool:
    rules = (company_format or {}).get("field_rules") or {}
    if str(company_format.get("line_item_regex") or "").strip():
        return True
    if rules.get("force_defaults") or rules.get("default_hsn") or rules.get("default_uqc") or rules.get("default_gst_rate"):
        return True
    return any(str(rules.get(k) or "").strip() for k in _FORMAT_REGEX_KEYS) or bool(
        str(rules.get("supplier_name_regex") or "").strip()
    )


def score_format_match(
    raw_text: str,
    source_file: str,
    company_format: dict[str, Any],
    payload: dict[str, Any],
    _text_ctx: dict[str, Any] | None = None,
    _regex_counts: tuple[int, int] | None = None,
) -> tuple[float, int, int]:
    """Score how well a saved Company Format matches an invoice (>0.90 threshold)."""
    rules = (company_format or {}).get("field_rules") or {}
    ctx = _text_ctx if _text_ctx is not None else _build_format_text_ctx(raw_text)
    text = ctx["text"]
    low = ctx["low"]
    clean_lines = ctx["clean_lines"]
    words_in_text = ctx["words_in_text"]

    if _regex_counts is not None:
        matched_rules, defined_rules = _regex_counts
    else:
        matched_rules, defined_rules = _count_format_regex_matches(text, company_format)

    fmt_name = (company_format.get("format_name") or "").lower()
    desc = (company_format.get("description") or "").lower()
    hint = (company_format.get("llm_format_hint") or "").lower()
    sample_name = (company_format.get("sample_pdf_name") or "").lower()
    src_low = (source_file or "").lower()

    meta_tokens = [
        t
        for t in re.findall(r"[a-z0-9]{3,}", f"{fmt_name} {desc} {hint} {sample_name}")
        if t not in _STOP_WORDS
    ]
    unique_tokens = list(dict.fromkeys(meta_tokens))
    token_hits = 0
    for tok in unique_tokens:
        if tok in low or tok in src_low:
            token_hits += 1
        else:
            tlen = len(tok)
            for w in words_in_text:
                if (2 * min(tlen, len(w))) / (tlen + len(w)) > 0.90 and SequenceMatcher(None, tok, w).ratio() > 0.90:
                    token_hits += 1
                    break
    token_ratio = (token_hits / len(unique_tokens)) if unique_tokens else 0.0

    layout_boost = token_ratio
    if sample_name:
        sample_stem = Path(sample_name).stem.replace("_", " ").replace("-", " ")
        layout_boost = max(_fuzzy_line_match_score(sample_stem, [], clean_lines=clean_lines), token_ratio)

    taxable = float(payload.get("taxable_value") or 0.0)
    taxes = (
        float(payload.get("cgst_amount") or 0.0)
        + float(payload.get("sgst_amount") or 0.0)
        + float(payload.get("igst_amount") or 0.0)
        + float(payload.get("cess_amount") or 0.0)
    )
    total = float(payload.get("invoice_total") or 0.0)
    round_off = float(payload.get("round_off") or 0.0)
    arith_ok = taxable > 0 and total > 0 and abs((taxable + taxes + round_off) - total) <= 1.5

    field_health = 0.0
    if str(payload.get("invoice_number") or "").strip():
        field_health += 0.22
    if str(payload.get("invoice_date") or "").strip():
        field_health += 0.20
    if arith_ok:
        field_health += 0.33
    elif taxable > 0 and total > 0:
        field_health += 0.14
    rec_name = str(payload.get("recipient_name") or "").strip()
    if rec_name and rec_name != "Walk-in / Cash Customer":
        field_health += 0.13
    if payload.get("line_items"):
        field_health += 0.12

    if defined_rules > 0:
        regex_ratio = matched_rules / defined_rules
        if matched_rules == 0:
            return round(min(0.45, 0.30 * field_health + 0.15 * layout_boost), 4), matched_rules, defined_rules
        fuzzy_sig = max(layout_boost, token_ratio, _fuzzy_line_match_score(rec_name, [], clean_lines=clean_lines))
        score = 0.56 * regex_ratio + 0.29 * field_health + 0.15 * fuzzy_sig
        if regex_ratio >= 0.80 and arith_ok and field_health >= 0.80:
            score = max(score, min(0.99, 0.92 + 0.07 * regex_ratio))
    else:
        if "all gst invoices" in fmt_name:
            score = min(0.915, 0.80 * field_health + 0.14 * max(0.5, token_ratio))
        else:
            fuzzy_sig = max(layout_boost, token_ratio)
            score = 0.52 * fuzzy_sig + 0.48 * field_health

    return round(min(1.0, max(0.0, score)), 4), matched_rules, defined_rules


def classify_and_extract_best_format(
    raw_text: str,
    source_file: str,
    saved_formats: list[dict[str, Any]],
    preferred_format: dict[str, Any] | None = None,
    table_hint: dict[str, Any] | None = None,
    min_threshold: float = FORMAT_FUZZY_THRESHOLD,
    allow_ocr_repair: bool = False,
) -> tuple[dict[str, Any], dict[str, Any] | None, float, bool]:
    """Run invoice text through ALL saved formats and classify via >90% fuzzy/rule criteria."""
    candidates: list[dict[str, Any]] = list(saved_formats or [])
    if preferred_format and not any(
        f.get("id") == preferred_format.get("id") and f.get("format_name") == preferred_format.get("format_name")
        for f in candidates
    ):
        candidates.insert(0, preferred_format)

    base_payload = extract_invoice_from_text(
        raw_text, source_file, company_format=None, table_hint=table_hint, allow_ocr_repair=allow_ocr_repair
    )
    if not candidates:
        return base_payload, None, float(base_payload.get("extraction_confidence", 0.0)), False

    text_ctx = _build_format_text_ctx(raw_text)
    if len(candidates) == 1 and not _format_modifies_extraction(candidates[0]):
        fmt = candidates[0]
        score, _matched, _defined = score_format_match(
            raw_text, source_file, fmt, base_payload, _text_ctx=text_ctx
        )
        base_payload["extraction_confidence"] = round(
            max(float(base_payload.get("extraction_confidence", 0.0)), score), 4
        )
        return base_payload, fmt, score, score > min_threshold

    pref_id = (preferred_format or {}).get("id")
    best_key: tuple[float, int, int, int] | None = None
    best_payload: dict[str, Any] = {}
    best_fmt: dict[str, Any] = candidates[0]
    best_score = 0.0

    for fmt in candidates:
        rx_counts = _count_format_regex_matches(text_ctx["text"], fmt)
        matched_rx, defined_rx = rx_counts
        if defined_rx > 0 and matched_rx == 0:
            # Defined regexes didn't match at all -> score_format_match ignores overrides anyway
            payload = base_payload
        elif _format_modifies_extraction(fmt):
            payload = extract_invoice_from_text(
                raw_text,
                source_file,
                company_format=fmt,
                table_hint=table_hint,
                allow_ocr_repair=allow_ocr_repair,
            )
        else:
            payload = base_payload

        score, matched_cnt, _defined_cnt = score_format_match(
            raw_text,
            source_file,
            fmt,
            payload,
            _text_ctx=text_ctx,
            _regex_counts=rx_counts,
        )
        is_pref = 1 if (pref_id is not None and fmt.get("id") == pref_id) else 0
        is_def = 1 if fmt.get("is_default") else 0
        rank_key = (score, matched_cnt, is_pref, is_def)
        if best_key is None or rank_key > best_key:
            best_key = rank_key
            best_payload = copy.deepcopy(payload) if payload is base_payload else payload
            best_fmt = fmt
            best_score = score

    matched_over_90 = best_score > min_threshold
    if best_payload:
        best_payload["extraction_confidence"] = round(
            max(float(best_payload.get("extraction_confidence", 0.0)), best_score), 4
        )
    return best_payload, best_fmt, best_score, matched_over_90


def extract_invoices_from_pdf(
    pdf_path: Path | str,
    backend: str = "AUTO",
    gemini_api_key: str = "",
    gemini_model: str = DEFAULT_GEMINI_MODEL,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    ollama_model: str = DEFAULT_OLLAMA_MODEL,
    company_format: dict[str, Any] | None = None,
    saved_formats: list[dict[str, Any]] | None = None,
) -> list[InvoiceRecord]:
    """Ingest a PDF (single invoice or multi-page invoice bundle) and return InvoiceRecords."""
    path = Path(pdf_path)
    fmt_name = (company_format or {}).get("format_name", "")

    selected = backend.upper().strip()
    if selected == "COMPANY_FORMAT" and company_format:
        selected = (company_format.get("extraction_mode") or "AUTO").upper().strip()

    need_scan_imgs = (selected == "GEMINI") or (selected == "AUTO" and bool(gemini_api_key.strip()))
    pages = extract_pdf_pages(path, render_scanned_images=need_scan_imgs)

    split_mode = _should_split_pages(pages, company_format)
    chunks: list[tuple[str, int, str, bool, list[bytes], dict[str, Any] | None]] = []

    if split_mode:
        for page_num, txt, is_scanned, img, table_hint in pages:
            label = f"{path.name} [Page {page_num}]"
            chunks.append((label, page_num, txt, is_scanned, [img] if img is not None else [], table_hint))
    else:
        combined_text = "\n".join(p[1] for p in pages if p[1]).strip()
        all_scanned = all(p[2] for p in pages)
        any_scanned = any(p[2] for p in pages)
        all_text_missing = len(combined_text) < 80
        imgs = [p[3] for p in pages if p[3] is not None]
        merged_table = merge_page_table_hints([p[4] for p in pages])
        chunks.append((path.name, 1 if len(pages) == 1 else 0, combined_text, all_text_missing or all_scanned, imgs, merged_table))

    records: list[InvoiceRecord] = []
    for source_label, page_num, raw_text, is_scanned, page_images, table_hint in chunks:
        mode = selected
        if mode == "AUTO":
            if gemini_api_key.strip():
                mode = "GEMINI"
            elif is_scanned:
                mode = "OLLAMA"
            else:
                mode = "OFFLINE_HEURISTIC"

        if mode == "GEMINI":
            if not gemini_api_key.strip():
                raise ValueError("Gemini API key is required for GEMINI extraction mode.")
            payload = _extract_with_gemini(
                raw_text,
                page_images if is_scanned else [],
                gemini_api_key.strip(),
                gemini_model,
                company_format=company_format,
            )
            records.append(
                _dict_to_invoice_record(
                    payload,
                    source_label,
                    f"GEMINI:{gemini_model}",
                    format_name=fmt_name,
                    source_path=str(path),
                    page_number=page_num,
                    raw_text=raw_text,
                )
            )
            continue

        if mode == "OLLAMA":
            try:
                payload = _extract_with_ollama(raw_text, ollama_url, ollama_model, company_format=company_format)
                records.append(
                    _dict_to_invoice_record(
                        payload,
                        source_label,
                        f"OLLAMA:{ollama_model}",
                        format_name=fmt_name,
                        source_path=str(path),
                        page_number=page_num,
                        raw_text=raw_text,
                    )
                )
                continue
            except Exception:
                # Fall back to PyMuPDF text/preview mode when Ollama is absent
                pass

        working_text = raw_text

        if saved_formats:
            payload, chosen_fmt, _score, _ok90 = classify_and_extract_best_format(
                working_text,
                source_label,
                saved_formats,
                preferred_format=company_format,
                table_hint=table_hint,
            )
            chosen_fmt_name = (chosen_fmt or {}).get("format_name", fmt_name)
        else:
            payload = extract_invoice_from_text(
                working_text,
                source_label,
                company_format=company_format,
                table_hint=table_hint,
            )
            chosen_fmt_name = fmt_name

        if not working_text.strip():
            payload["extraction_confidence"] = 0.25
            method_tag = "IMAGE_PREVIEW_NEEDED"
        else:
            method_tag = "PYMUPDF_TABLE" if table_hint else "PYMUPDF_HEURISTIC"

        records.append(
            _dict_to_invoice_record(
                payload,
                source_label,
                method_tag,
                format_name=chosen_fmt_name,
                source_path=str(path),
                page_number=page_num,
                raw_text=working_text,
            )
        )

    return records
