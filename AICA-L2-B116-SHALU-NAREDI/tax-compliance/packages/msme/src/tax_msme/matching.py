from __future__ import annotations

import re
import uuid
from typing import Any

from rapidfuzz import fuzz

from tax_msme.models import MsmeCategory, Vendor


def normalize_name(name: str) -> str:
    s = name.upper()
    s = re.sub(r"\b(PVT|LTD|LIMITED|PRIVATE|LLP|INC)\b", "", s)
    s = re.sub(r"[^A-Z0-9]", "", s)
    return s


def match_vendor(
    row: dict[str, Any],
    vendors: list[Vendor],
) -> tuple[Vendor | None, float, str]:
    pan = row.get("pan_raw")
    gstin = row.get("gstin_raw")
    raw_name = row.get("vendor_name_raw", "")

    if pan:
        for v in vendors:
            if v.pan and v.pan.upper() == pan:
                return v, 1.0, "pan"
    if gstin:
        for v in vendors:
            if v.gstin and v.gstin.upper() == gstin:
                return v, 0.98, "gstin"

    norm = normalize_name(raw_name)
    best: Vendor | None = None
    best_score = 0.0
    for v in vendors:
        score = fuzz.ratio(norm, normalize_name(v.name)) / 100.0
        if score > best_score:
            best_score = score
            best = v
    if best and best_score >= 0.85:
        return best, best_score, "fuzzy_name"
    return None, best_score, "unmatched"


def vendor_from_udyam(
    org_id: uuid.UUID,
    client_id: uuid.UUID,
    udyam: dict[str, Any],
) -> Vendor:
    cat = MsmeCategory.unknown
    if udyam.get("category") == "micro":
        cat = MsmeCategory.micro
    elif udyam.get("category") == "small":
        cat = MsmeCategory.small
    return Vendor(
        org_id=org_id,
        client_id=client_id,
        name=udyam.get("enterprise_name") or "Unknown Enterprise",
        pan=udyam.get("pan"),
        is_msme=True,
        category=cat,
        udyam_number=udyam.get("udyam_number"),
        meta={"source": "udyam_pdf"},
    )