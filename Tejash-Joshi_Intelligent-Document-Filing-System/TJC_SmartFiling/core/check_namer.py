"""Descriptive names for documents put aside in MANUAL CHECK.

A document that could not be filed still gets a useful name, built ONLY from values that were read reliably:

* text PDFs, Word, Excel: values come straight from the document text;
* scans and photos (OCR): a value is used only if every word of it was read with high confidence in at least one
  OCR pass, GSTINs only after their check character verified them, and dates only when they are plausible (not after
  the day the file arrived, not more than ~18 months before it). Invoice numbers must also read the same in two
  passes. Anything doubtful is left out - never guessed.

The name always starts with "CHECK_" so it is clear that a person still has to look at it, e.g.
    CHECK_Invoice_2026-11-12_KESHMA_CREATIONS_PVT_LTD.jpeg
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from pathlib import Path

from core.ocr_engine import word_key
from utils.security_utils import sanitize_component

MIN_WORD_CONF = 85.0
MIN_DATE_CONF = 75.0
_DATE_RX = re.compile(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?!\d)")
_NOT_NAME = re.compile(r"TAX|INVOICE|GSTIN|PAN|ORIGINAL|DUPLICATE|BILL|ESTIMATE|CHALLAN|PHONE|MOB|EMAIL|E-MAIL|"
                       r"ADDRESS|SHOP|PLOT|ROAD|DATE|STATE|CODE|NO\b|WWW|@|NOTE\s+OF|PAYMENT", re.I)
# copy markers printed beside the supplier name ("Triplicate", "Original for Recipient", "Supplier copy")
_COPY_WORDS = re.compile(r"(?i)\b(?:(?:original|duplicate|triplicate|quadruplicate|extra)(?:\s+copy)?"
                         r"(?:\s+for\s+(?:recipient|buyer|transporter|supplier|assessee))?|"
                         r"(?:recipient|buyer|transporter|supplier|office|customer)(?:'?s)?\s+copy|copy)\b")


def clean_name(name: str) -> str:
    """Remove copy-marker words from a party name; keeps the rest of the name."""
    return re.sub(r"\s{2,}", " ", _COPY_WORDS.sub(" ", name or "")).strip(" .-,:")


def received_date(path: Path) -> date:
    """Day the file arrived: a date in the filename (WhatsApp, scanners) or the file's modification date."""
    m = re.search(r"(20\d{2})-(\d{2})-(\d{2})", path.name)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).date()
    except OSError:
        return date.today()


class _Trust:
    def __init__(self, doc):
        self.ocr = bool(doc.used_ocr)
        self.passes = list(doc.ocr_passes or [])
        self.conf: dict[str, float] = {}
        for _t, _c, wc in self.passes:
            for k, v in wc.items():
                self.conf[k] = max(self.conf.get(k, 0.0), v)

    def word_ok(self, w: str, minimum: float = MIN_WORD_CONF) -> bool:
        return not self.ocr or self.conf.get(word_key(w), 0.0) >= minimum

    def value_ok(self, value: str, minimum: float = MIN_WORD_CONF) -> bool:
        if not value:
            return False
        if not self.ocr:
            return True
        if self.conf.get(word_key(value), 0.0) >= minimum:
            return True
        words = [w for w in re.split(r"\s+", value.strip()) if word_key(w)]
        return bool(words) and all(self.word_ok(w, minimum) for w in words)

    def in_passes(self, value: str) -> int:
        """In how many OCR passes the value appears (ignoring spaces / case)."""
        v = re.sub(r"\s+", "", value.upper())
        return sum(1 for t, _c, _w in self.passes if v and v in re.sub(r"\s+", "", t.upper()))


def _parse(d: str, m: str, y: str) -> date | None:
    yy = int(y) + (2000 if len(y) == 2 else 0)
    try:
        return date(yy, int(m), int(d))
    except ValueError:
        return None


def pick_date(doc, info, arrived: date) -> date | None:
    lo, hi = arrived - timedelta(days=550), arrived + timedelta(days=1)
    plausible = lambda x: x is not None and lo <= x <= hi
    trust = _Trust(doc)
    if not trust.ocr:
        return info.doc_date if plausible(info.doc_date) else None
    best: tuple[float, date] | None = None
    votes: dict[date, int] = {}
    for text, _c, wc in trust.passes:
        for m in _DATE_RX.finditer(text):
            dt = _parse(*m.groups())
            if not plausible(dt):
                continue      # e.g. "12-11-2028" read for "12-11-2026" on a bill that arrived in 2026
            votes[dt] = votes.get(dt, 0) + 1
            c = wc.get(word_key(m.group(0)), 0.0)
            if best is None or c > best[0]:
                best = (c, dt)
    if best is None:
        return None
    if best[0] >= MIN_DATE_CONF or votes.get(best[1], 0) >= 2:
        return best[1]
    return None


def issuer_name(doc, parties) -> str:
    """Name of the business that issued the document (letterhead / supplier section)."""
    trust = _Trust(doc)
    for p in parties or []:
        name = clean_name(p.name)
        if p.role == "supplier" and len(name) >= 3 and trust.value_ok(name) and not _NOT_NAME.search(name):
            return name
    texts = [t for t, _c, _w in trust.passes] if trust.ocr else [doc.text]
    for text in texts:
        for line in text.splitlines()[:5]:
            words = [w for w in clean_name(line).split()
                     if re.fullmatch(r"[A-Za-z&][A-Za-z&.\-']*", w) and trust.word_ok(w)]
            name = " ".join(words).strip(" .-")
            if len(words) >= 2 and len(name) >= 5 and not _NOT_NAME.search(name):
                return name
    return ""


def _part(s: str) -> str:
    return sanitize_component(re.sub(r"[.,]", " ", s), 60).replace(" ", "_")


def propose_check_name(path: Path, doc, info, parties, category: str | None, category_label: str,
                       counterparty: str = "") -> str | None:
    """Ordinary filename for a file going to MANUAL CHECK - <Type>_<date>_<party>[_Inv<no>].<ext> - built from
    reliably read values only. None (keep the original name) when the type is unknown or too little is certain."""
    if doc is None or not (doc.text or "").strip():
        return None
    if not category or category == "unclassified":
        return None
    trust = _Trust(doc)
    if category in ("purchase_invoice", "sales_invoice"):
        kind = "Purchase" if category == "purchase_invoice" else "Sales"
    elif category == "invoice":
        kind = "Invoice"
    elif category == "bank_statement" and getattr(info, "bank_code", None):
        kind = info.bank_code + (f"_{info.account_last4}" if getattr(info, "account_last4", None) else "")
    else:
        kind = (category_label or category).replace(" ", "").replace("-", "")
    dt = pick_date(doc, info, received_date(path)) if info is not None else None
    counterparty = clean_name(counterparty)
    holder = clean_name(getattr(info, "account_holder", "") or "") if category == "bank_statement" else ""
    if holder and trust.value_ok(holder):
        party = holder
    elif counterparty and trust.value_ok(counterparty):
        party = counterparty
    else:
        party = issuer_name(doc, parties)
    inv = getattr(info, "invoice_no", "") or ""
    if inv and not re.search(r"[1-9]", inv):          # "0", "00" - not a real number
        inv = ""
    if inv and not (trust.value_ok(inv) and (not trust.ocr or trust.in_passes(inv) >= 2)):
        inv = ""
    if not (dt or party):
        return None
    parts = [_part(kind)]
    if dt:
        parts.append(dt.isoformat())
    if party:
        parts.append(_part(party))
    if inv:
        parts.append("Inv" + _part(inv.replace("/", "-")))
    name = "_".join(p for p in parts if p)
    return sanitize_component(name, 150) + path.suffix.lower()
