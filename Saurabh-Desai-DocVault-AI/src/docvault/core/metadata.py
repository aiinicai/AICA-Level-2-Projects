"""Deterministic metadata extraction: identifiers, dates, financial periods, references, clients.

Identifier checks are *format validation only* (including the GSTIN check character). They
do not verify an identifier with any government portal.

Indian financial year (FY) runs 1 April – 31 March; assessment year (AY) = FY + 1.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass, field

PAN_RE = re.compile(r"\b([A-Z]{3}[ABCFGHLJPT][A-Z]\d{4}[A-Z])\b")
GSTIN_RE = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
TAN_RE = re.compile(r"\b([A-Z]{4}\d{5}[A-Z])\b")
FY_RE = re.compile(r"\b(?:F\.?\s?Y\.?|Financial\s+Year|Previous\s+Year|Year\s+ended)\s*[:\-]?\s*(20\d{2})\s*[-–/]\s*(20)?(\d{2})\b", re.I)
AY_RE = re.compile(r"\b(?:A\.?\s?Y\.?|Assessment\s+Year)\s*[:\-]?\s*(20\d{2})\s*[-–/]\s*(20)?(\d{2})\b", re.I)
INVOICE_RE = re.compile(r"\b(?:Invoice|Bill|Credit\s+Note|Debit\s+Note|Note)\s*(?:No\.?|Number|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{2,30})", re.I)
REFERENCE_RE = re.compile(r"\b(?:Ref(?:erence)?\.?\s*(?:No\.?|Number)?|DIN|ARN|Acknowledg(?:e)?ment\s+(?:No\.?|Number)|Document\s+Identification\s+Number)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{4,40})", re.I)
SECTION_RE = re.compile(r"\b(?:u/s\.?|under\s+section|section|sec\.)\s*(\d{1,3}[A-Z]{0,3}(?:\(\d+[a-z]?\))*)", re.I)
RETURN_PERIOD_RE = re.compile(r"\b(?:Return\s+Period|Tax\s+Period|Period)\s*[:\-]?\s*([A-Za-z]{3,9})[\s,\-]+(20\d{2})", re.I)
CLIENT_LABEL_RE = re.compile(
    r"^\s*(?:Name\s+of\s+(?:the\s+)?(?:Assessee|Taxpayer|Client|Company|Deductee|Employee)|Legal\s+Name(?:\s+of\s+Business)?|"
    r"Billed\s+To|Bill\s+To|Buyer|Account\s+(?:Holder|Name)|Customer\s+Name|Client)\s*[:\-]\s*(?:M/s\.?\s*)?(.{3,80})$",
    re.I | re.M)

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
DATE_PATTERNS = [
    (re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](20\d{2})\b"), "dmy"),
    (re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s\-]+([A-Za-z]{3,9})[\s,\-]+(20\d{2})\b"), "dMy"),
    (re.compile(r"\b([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(20\d{2})\b"), "Mdy"),
]
DATE_LABEL_RE = re.compile(r"(?:Invoice\s+Date|Date\s+of\s+(?:Issue|Filing|Notice|Order)|Dated|Date)\s*[:\-]?\s*$", re.I)

GST_STATE_CODES = {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}
_GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_check_char(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        v = _GST_CHARS.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return _GST_CHARS[(36 - total % 36) % 36]


def valid_pan(pan: str) -> bool:
    return bool(PAN_RE.fullmatch(pan or ""))


def valid_tan(tan: str) -> bool:
    return bool(TAN_RE.fullmatch(tan or ""))


def valid_gstin(g: str) -> bool:
    if not g or not GSTIN_RE.fullmatch(g):
        return False
    if g[:2] not in GST_STATE_CODES or not valid_pan(g[2:12]):
        return False
    return gstin_check_char(g[:14]) == g[14]


def fy_of_date(d: dt.date) -> str:
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def _fy_label(start: int, end_two: str) -> str | None:
    if int(end_two) != (start + 1) % 100:
        return None
    return f"{start}-{end_two}"


def _month(name: str) -> int | None:
    return MONTHS.get(name[:3].lower())


def parse_dates(text: str) -> list[tuple[dt.date, int]]:
    found = []
    for rx, kind in DATE_PATTERNS:
        for m in rx.finditer(text):
            try:
                a, b, c = m.groups()
                if kind == "dmy":
                    d = dt.date(int(c), int(b), int(a))
                elif kind == "ymd":
                    d = dt.date(int(a), int(b), int(c))
                elif kind == "dMy":
                    mo = _month(b)
                    if not mo:
                        continue
                    d = dt.date(int(c), mo, int(a))
                else:
                    mo = _month(a)
                    if not mo:
                        continue
                    d = dt.date(int(c), mo, int(b))
                if 2000 <= d.year <= 2100:
                    found.append((d, m.start()))
            except ValueError:
                continue
    found.sort(key=lambda x: x[1])
    return found


@dataclass
class MetadataResult:
    pan: list[str] = field(default_factory=list)
    gstin: list[str] = field(default_factory=list)
    tan: list[str] = field(default_factory=list)
    invalid_identifiers: list[str] = field(default_factory=list)
    document_date: str | None = None
    date_source: str | None = None
    all_dates: list[str] = field(default_factory=list)
    financial_year: str | None = None
    fy_source: str | None = None
    fy_mentions: list[str] = field(default_factory=list)
    assessment_year: str | None = None
    invoice_number: str | None = None
    reference_number: str | None = None
    notice_section: str | None = None
    client_id: int | None = None
    client_name: str | None = None
    client_match: str | None = None
    client_candidate: str | None = None
    review_reasons: list[str] = field(default_factory=list)
    conflicting_dates: bool = False
    ambiguous_period: bool = False

    def as_fields(self) -> list[tuple[str, str, str]]:
        rows = []
        for f in ("pan", "gstin", "tan"):
            for v in getattr(self, f):
                rows.append((f.upper(), v, "regex + format validation"))
        simple = [("Document date", self.document_date, self.date_source), ("Financial year", self.financial_year, self.fy_source),
                  ("Assessment year", self.assessment_year, "explicit text"), ("Invoice number", self.invoice_number, "regex"),
                  ("Reference number", self.reference_number, "regex"), ("Notice section", self.notice_section, "regex"),
                  ("Client", self.client_name, self.client_match), ("Client candidate (unverified)", self.client_candidate, "label pattern")]
        rows += [(k, v, s or "") for k, v, s in simple if v]
        if self.fy_mentions:
            rows.append(("FY mentions", ", ".join(self.fy_mentions), "explicit text"))
        if self.invalid_identifiers:
            rows.append(("Invalid-format identifiers", ", ".join(self.invalid_identifiers), "format validation"))
        return rows


class ClientMatcher:
    """Matches document text against the local client master (names, aliases, PAN, GSTIN, TAN)."""

    def __init__(self, clients: list[dict]):
        self.clients = []
        for c in clients:
            aliases = c.get("aliases") or []
            if isinstance(aliases, str):
                try:
                    aliases = json.loads(aliases)
                except ValueError:
                    aliases = [a.strip() for a in aliases.split(",") if a.strip()]
            names = [c["name"]] + [a for a in aliases if a]
            pats = [re.compile(r"(?<![A-Za-z])" + re.escape(n) + r"(?![A-Za-z])", re.I) for n in names if len(n) >= 3]
            self.clients.append({"id": c["id"], "name": c["name"], "patterns": pats,
                                 "ids": {x.upper() for x in (c.get("pan"), c.get("gstin"), c.get("tan")) if x}})

    @classmethod
    def from_db(cls, db) -> "ClientMatcher":
        return cls([dict(r) for r in db.query("SELECT * FROM clients")])

    def match(self, text: str, identifiers: set[str]) -> tuple[int | None, str | None, str | None]:
        id_hits = [c for c in self.clients if c["ids"] & identifiers]
        if len(id_hits) == 1:
            return id_hits[0]["id"], id_hits[0]["name"], "identifier match (client master)"
        name_hits = [c for c in self.clients if any(p.search(text) for p in c["patterns"])]
        if len(name_hits) == 1:
            return name_hits[0]["id"], name_hits[0]["name"], "name/alias match (client master)"
        if len(name_hits) > 1 or len(id_hits) > 1:
            return None, None, "multiple clients matched"
        return None, None, None


def extract_metadata(text: str, filename: str = "", matcher: ClientMatcher | None = None) -> MetadataResult:
    r = MetadataResult()
    body = text or ""
    upper = body.upper()
    # Identifiers -----------------------------------------------------------------
    for g in dict.fromkeys(GSTIN_RE.findall(upper)):
        (r.gstin if valid_gstin(g) else r.invalid_identifiers).append(g)
    gst_pans = {g[2:12] for g in r.gstin}
    for p in dict.fromkeys(PAN_RE.findall(upper)):
        if p not in gst_pans or re.search(r"PAN\W{0,5}" + p, upper):
            r.pan.append(p)
    r.tan = [t for t in dict.fromkeys(TAN_RE.findall(upper)) if re.search(r"TAN\W{0,15}" + t, upper)]
    # Dates -------------------------------------------------------------------------
    dates = parse_dates(body)
    r.all_dates = list(dict.fromkeys(d.isoformat() for d, _ in dates))
    labelled, label = None, ""
    for d, pos in dates:
        lm = DATE_LABEL_RE.search(body[max(0, pos - 30):pos])
        if lm:
            labelled, label = d, lm.group(0).lower()
            break
    if labelled:
        r.document_date, r.date_source = labelled.isoformat(), "labelled date in text"
    elif dates:
        r.document_date, r.date_source = dates[0][0].isoformat(), "first date in text"
    # Financial periods ----------------------------------------------------------------
    fys = []
    for m in FY_RE.finditer(body):
        lab = _fy_label(int(m.group(1)), m.group(3))
        if lab:
            fys.append(lab)
    ays = []
    for m in AY_RE.finditer(body):
        lab = _fy_label(int(m.group(1)), m.group(3))
        if lab:
            ays.append(lab)
    r.fy_mentions = list(dict.fromkeys(fys))
    ays = list(dict.fromkeys(ays))
    if len(ays) == 1:
        r.assessment_year = ays[0]
    elif len(ays) > 1:
        r.review_reasons.append(f"Multiple assessment years mentioned: {', '.join(ays)}")
        r.ambiguous_period = True
    period_fy = None
    pm = RETURN_PERIOD_RE.search(body)
    if pm and _month(pm.group(1)):
        period_fy = fy_of_date(dt.date(int(pm.group(2)), _month(pm.group(1)), 1))
    if len(r.fy_mentions) == 1:
        r.financial_year, r.fy_source = r.fy_mentions[0], "explicit FY in text"
    elif len(r.fy_mentions) > 1:
        r.ambiguous_period = True
        r.review_reasons.append(f"Multiple financial years mentioned: {', '.join(r.fy_mentions)}")
    elif r.assessment_year:
        s = int(r.assessment_year[:4]) - 1
        r.financial_year, r.fy_source = f"{s}-{(s + 1) % 100:02d}", "derived from explicit AY"
    elif period_fy:
        r.financial_year, r.fy_source = period_fy, "derived from return/tax period"
    elif r.document_date:
        r.financial_year = fy_of_date(dt.date.fromisoformat(r.document_date))
        r.fy_source = "derived from document date (Apr–Mar rule)"
    if r.financial_year and r.assessment_year:
        s = int(r.assessment_year[:4]) - 1
        if r.financial_year != f"{s}-{(s + 1) % 100:02d}":
            r.ambiguous_period = True
            r.review_reasons.append(f"FY {r.financial_year} is inconsistent with AY {r.assessment_year}")
    # References ----------------------------------------------------------------------
    m = INVOICE_RE.search(body)
    if m:
        r.invoice_number = m.group(1).strip("-/")
    if r.document_date and r.financial_year and r.fy_source and r.fy_source.startswith("explicit") \
            and r.date_source == "labelled date in text":
        ddate = dt.date.fromisoformat(r.document_date)
        d_fy = fy_of_date(ddate)
        fy_start = dt.date(int(r.financial_year[:4]), 4, 1)
        # A transaction date (invoice/bill/note) outside the stated FY, or any document dated before the stated
        # FY began, is a conflicting-date condition. Reports/returns dated after year-end are normal.
        transactional = "invoice" in label or "bill" in label or (r.invoice_number is not None and label.startswith("date"))
        if d_fy != r.financial_year and (transactional or ddate < fy_start):
            r.conflicting_dates = True
            r.review_reasons.append(
                f"Document date {r.document_date} falls in FY {d_fy} but text states FY {r.financial_year}")
    m = REFERENCE_RE.search(body)
    if m:
        r.reference_number = m.group(1).strip("-/")
    m = SECTION_RE.search(body)
    if m:
        r.notice_section = m.group(1)
    # Client --------------------------------------------------------------------------
    if matcher is not None:
        cid, cname, how = matcher.match(body + "\n" + filename, set(r.pan) | set(r.gstin) | set(r.tan))
        r.client_id, r.client_name, r.client_match = cid, cname, how
        if how == "multiple clients matched":
            r.review_reasons.append("Text matches more than one client in the client master")
    m = CLIENT_LABEL_RE.search(body)
    if m:
        r.client_candidate = m.group(1).strip().rstrip(".,")[:80]
    return r
