"""
Last line of defence before an AI call: scans the outgoing (already masked)
text for anything that still looks like a client identifier. If something is
found, the call is blocked and the user is shown what was caught.
"""
from __future__ import annotations

import re

CHECKS = [
    ("PAN", r"\b[A-Z]{3}[ABCFGHLJPTK][A-Z]\d{4}[A-Z]\b"),
    ("CIN", r"\b[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b"),
    ("GSTIN", r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b"),
    ("IFSC", r"\b[A-Z]{4}0[A-Z0-9]{6}\b"),
    ("Udyam number", r"\bUDYAM-[A-Z]{2}-\d{2}-\d{7}\b"),
    ("E-mail", r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"),
    ("Mobile number", r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)"),
    ("Long number (account / loan no.)", r"(?<![\w.])\d{9,18}(?![\w.])"),
]


def scan(text: str, extra_names: list[str] | None = None) -> list[dict]:
    """Return a list of findings; empty list means the text is safe to send."""
    findings = []
    for label, rx in CHECKS:
        for m in re.finditer(rx, text or ""):
            findings.append({"type": label, "value": m.group(0), "at": m.start()})
    for name in extra_names or []:
        for word in distinctive_words(name):
            m = re.search(rf"(?<![A-Za-z]){re.escape(word)}(?![A-Za-z])", text or "", re.I)
            if m:
                findings.append({"type": "Client name word", "value": m.group(0), "at": m.start()})
    return findings


_COMMON = set("""PRIVATE LIMITED LTD PVT INDIA INDIAN COMPANY CORPORATION SERVICES SERVICE BANK
HOLDINGS ENTERPRISES ENTERPRISE INDUSTRIES TRADING LOGISTICS SHIPPING FINANCE FINANCIAL
CAPITAL GROUP INTERNATIONAL GLOBAL SOLUTIONS TECHNOLOGIES PRODUCTS AGENCIES AGENCY
FREIGHT PORT PORTS TRANSPORT ROAD FLOOR UNIT STREET KOLKATA MUMBAI DELHI CHENNAI
BENGAL WEST EAST NORTH SOUTH SONS BROTHERS ASSOCIATES""".split())


def distinctive_words(name: str) -> list[str]:
    """Words of a client name that would identify it on their own (BOTHRA, CHATTERJEE ...)."""
    return [w for w in re.findall(r"[A-Za-z]{5,}", name or "") if w.upper() not in _COMMON]


def redact_preview(value: str) -> str:
    """Show the user what was caught without fully printing it again."""
    if len(value) <= 4:
        return "*" * len(value)
    return value[:2] + "*" * (len(value) - 4) + value[-2:]
