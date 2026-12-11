from __future__ import annotations

import re
from typing import Any

from rapidfuzz import fuzz


def retrieve_statute_chunks(
    allegation: dict[str, Any],
    corpus: list[dict[str, Any]],
    top_k: int = 3,
) -> list[dict[str, Any]]:
    text = allegation.get("text", "").lower()
    keywords: list[str] = []
    if "itc" in text or "input tax" in text:
        keywords.extend(["16", "input tax credit", "ineligible"])
    if "mismatch" in text or "2b" in text:
        keywords.extend(["matching", "reversal", "rule"])
    section_hits = set(re.findall(r"section\s*(\d+[a-z]?)", text, re.I))

    scored: list[tuple[float, dict[str, Any]]] = []
    for ch in corpus:
        score = fuzz.partial_ratio(text[:500], ch["content"].lower()) / 100.0
        for kw in keywords:
            if kw in ch["content"].lower():
                score += 0.15
        if ch["section"] in section_hits or ch["section"] in text:
            score += 0.25
        scored.append((score, ch))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored[:top_k]]


DEFAULT_STATUTE_CORPUS: list[dict[str, Any]] = [
    {
        "act": "CGST",
        "section": "16",
        "title": "Eligibility and conditions for ITC",
        "content": "Section 16 CGST Act: A registered person is entitled to ITC on goods or services used "
        "in the course of business, subject to possession of tax invoice/debit note and receipt of goods/services.",
    },
    {
        "act": "CGST",
        "section": "42",
        "title": "Matching, reversal and reclaim",
        "content": "Section 42 CGST Act provides for matching of ITC claimed with details of outward supplies. "
        "Mismatches may lead to reversal in GSTR-3B with re-claim upon reconciliation.",
    },
    {
        "act": "CGST",
        "section": "73",
        "title": "Determination of tax not paid or short paid",
        "content": "Section 73 CGST Act: Procedure for determination of tax not paid, short paid, or ITC wrongly availed "
        "for non-fraud cases, including show-cause notice and opportunity of being heard.",
    },
    {
        "act": "CGST",
        "section": "74",
        "title": "Determination of tax in fraud cases",
        "content": "Section 74 CGST Act applies where tax not paid or ITC availed by reason of fraud, wilful misstatement or "
        "suppression of facts, with extended limitation and penal consequences.",
    },
]