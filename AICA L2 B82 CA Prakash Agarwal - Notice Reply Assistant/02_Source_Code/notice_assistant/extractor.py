"""Reads a notice (PDF / DOCX / TXT) and pulls out the key particulars.

Everything here is rule-based (regular expressions), so it works without any
AI service and gives the same answer every time. The AI layer (llm.py) is used
only for understanding the issues and drafting - never for dates or amounts.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field, asdict
from datetime import date

# ---------------------------------------------------------------- reading files


def read_notice(file_name: str, data: bytes) -> str:
    """Return plain text from an uploaded notice file."""
    name = file_name.lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        return normalise(text)
    if name.endswith(".docx"):
        import docx  # python-docx

        document = docx.Document(io.BytesIO(data))
        parts = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return normalise("\n".join(parts))
    return normalise(data.decode("utf-8", errors="ignore"))


def normalise(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------------------------------------------------------------- patterns

GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
PAN_RE = re.compile(r"\b[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z]\b")
DIN_RE = re.compile(r"\bDIN\s*(?:No\.?|Number)?\s*[:\-]?\s*([A-Z0-9][A-Z0-9/().\-]{9,})", re.I)
REF_RE = re.compile(
    r"\b(?:Reference|Ref\.?|Notice|Letter|Case)\s*(?:No\.?|Number|ID)\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9/().\-]{3,})",
    re.I,
)
AMOUNT_RE = re.compile(
    r"(?:Rs\.?|INR|₹)\s*([0-9]{1,3}(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})?|[0-9]+(?:\.[0-9]{1,2})?)(?:\s*/-)?",
    re.I,
)
SECTION_RE = re.compile(
    r"\b(?:section|sec\.|u/s\.?|under section)\s*(\d{1,3}[A-Z]{0,2}(?:\s?\(\s?[0-9A-Za-z]{1,4}\s?\))*)",
    re.I,
)
RULE_RE = re.compile(r"\brule\s*(\d{1,3}[A-Z]{0,2}(?:\(\s?[0-9A-Za-z]{1,4}\s?\))*)", re.I)
FY_RE = re.compile(r"\b(?:F\.?\s?Y\.?|financial year)\s*[:\-]?\s*(20\d{2}\s?[-–]\s?\d{2,4})", re.I)
AY_RE = re.compile(r"\b(?:A\.?\s?Y\.?|assessment year)\s*[:\-]?\s*(20\d{2}\s?[-–]\s?\d{2,4})", re.I)

MONTHS = {
    m: i
    for i, names in enumerate(
        [
            ("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"),
            ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
            ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"), ("dec", "december"),
        ],
        start=1,
    )
    for m in names
}
NUM_DATE_RE = re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b")
WORD_DATE_RE = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")[a-z]*\.?,?\s+(20\d{2})\b",
    re.I,
)

NOTICE_DATE_LABEL_RE = re.compile(r"\b(?:date(?:d)?|date of (?:notice|issue|intimation|communication))\b\s*[:\-]?\s*", re.I)
DUE_BY_RE = re.compile(
    r"(?:on or before|not later than|latest by|reply by|respond by|due date(?: for reply)?(?: is)?)\s*[:\-]?\s*",
    re.I,
)
WITHIN_DAYS_RE = re.compile(r"within\s+(?:a period of\s+)?(\d{1,3}|seven|fifteen|thirty)\s*(?:\(\w+\)\s*)?(working\s+)?days", re.I)
WORD_NUM = {"seven": 7, "fifteen": 15, "thirty": 30}

ISSUE_KEYWORDS = re.compile(
    r"discrepanc|mismatch|excess|short|difference|not (?:been )?reported|not declared|ineligible|"
    r"disallow|addition|adjustment|suppress|non[- ]payment|not (?:been )?paid|reversal|blocked|cancel|"
    r"variance|under[- ]?report|availed|inadmissible",
    re.I,
)
ISSUE_START_RE = re.compile(r"^\s*(?:\d{1,2}[.)]|\(?[ivx]{1,4}[.)]|\([a-z0-9]{1,2}\)|[a-z][.)])\s+", re.I)


# ---------------------------------------------------------------- helpers


def _to_date(d: str, m: str, y: str) -> date | None:
    try:
        month = int(m) if m.isdigit() else (MONTHS.get(m.lower()) or MONTHS[m.lower()[:3]])
        return date(int(y), month, int(d))
    except (ValueError, KeyError):
        return None


def find_dates(text: str) -> list[tuple[int, date]]:
    """All dates in the text with their character position, in order."""
    found: list[tuple[int, date]] = []
    for m in NUM_DATE_RE.finditer(text):
        dt = _to_date(m.group(1), m.group(2), m.group(3))
        if dt:
            found.append((m.start(), dt))
    for m in WORD_DATE_RE.finditer(text):
        dt = _to_date(m.group(1), m.group(2), m.group(3))
        if dt:
            found.append((m.start(), dt))
    return sorted(found, key=lambda x: x[0])


def _first_date_after(text: str, pos: int, window: int = 40) -> date | None:
    for p, dt in find_dates(text[pos : pos + window]):
        return dt
    return None


def parse_amount(raw: str) -> float:
    return float(raw.replace(",", ""))


def format_inr(value: float | None) -> str:
    """Indian digit grouping: 12,34,567.00"""
    if value is None:
        return "-"
    neg = value < 0
    value = abs(value)
    rupees, paise = f"{value:.2f}".split(".")
    if len(rupees) > 3:
        head, tail = rupees[:-3], rupees[-3:]
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
        rupees = f"{head},{tail}"
    return f"{'-' if neg else ''}Rs. {rupees}.{paise}"


def _dedupe(items):
    seen, out = set(), []
    for item in items:
        key = re.sub(r"\s+", "", item).lower()
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


# ---------------------------------------------------------------- main extraction


@dataclass
class NoticeFacts:
    law: str = "Unknown"
    gstins: list[str] = field(default_factory=list)
    pans: list[str] = field(default_factory=list)
    din: str | None = None
    reference_no: str | None = None
    notice_date: date | None = None
    stated_due_date: date | None = None
    stated_days: int | None = None
    stated_working_days: bool = False
    financial_years: list[str] = field(default_factory=list)
    assessment_years: list[str] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)
    amounts: list[float] = field(default_factory=list)
    largest_amount: float | None = None
    candidate_issues: list[str] = field(default_factory=list)
    mentions_it_act_2025: bool = False

    def as_dict(self) -> dict:
        d = asdict(self)
        for k in ("notice_date", "stated_due_date"):
            d[k] = d[k].strftime("%d.%m.%Y") if d[k] else None
        return d


def detect_law(text: str, gstins: list[str], pans: list[str]) -> str:
    gst_score = len(gstins) * 3 + len(
        re.findall(r"\b(?:CGST|SGST|IGST|WBGST|UTGST|GSTR-?\s?\d|Goods and Services Tax|GST)\b", text, re.I)
    )
    it_score = len(
        re.findall(
            r"income[- ]tax|assessing officer|\bCPC\b|assessment year|\bITR\b|e-proceeding|faceless",
            text,
            re.I,
        )
    )
    if gst_score == 0 and it_score == 0:
        return "Unknown"
    return "GST" if gst_score >= it_score else "Income Tax"


def extract_issue_paragraphs(text: str, limit: int = 12) -> list[str]:
    """Rule-based guess at the issues raised: numbered paragraphs that talk about a discrepancy."""
    blocks: list[str] = []
    current: list[str] = []
    for line in text.split("\n"):
        if ISSUE_START_RE.match(line):
            if current:
                blocks.append(" ".join(current))
            current = [line.strip()]
        elif current and line.strip():
            current.append(line.strip())
        elif current and not line.strip():
            blocks.append(" ".join(current))
            current = []
    if current:
        blocks.append(" ".join(current))
    issues = [b for b in blocks if ISSUE_KEYWORDS.search(b) and len(b) > 40]
    return [ISSUE_START_RE.sub("", re.sub(r"\s+", " ", b), count=1)[:600] for b in issues][:limit]


def extract_facts(text: str) -> NoticeFacts:
    facts = NoticeFacts()
    facts.gstins = _dedupe(GSTIN_RE.findall(text))
    gstin_pans = {g[2:12] for g in facts.gstins}
    facts.pans = [p for p in _dedupe(PAN_RE.findall(text)) if p not in gstin_pans]
    facts.law = detect_law(text, facts.gstins, facts.pans)
    facts.mentions_it_act_2025 = bool(re.search(r"income[- ]tax act,?\s*2025", text, re.I))

    m = DIN_RE.search(text)
    if m:
        facts.din = m.group(1).rstrip(".,;)")
    r = REF_RE.search(text[:3000])
    if r:
        facts.reference_no = r.group(1).rstrip(".,;")

    # Notice date: first date right after a "Date:" label, else the first date in the document
    for lab in NOTICE_DATE_LABEL_RE.finditer(text[:3000]):
        dt = _first_date_after(text, lab.end())
        if dt:
            facts.notice_date = dt
            break
    if facts.notice_date is None:
        dates = find_dates(text[:3000])
        if dates:
            facts.notice_date = dates[0][1]

    # Due date / period stated in the notice itself (this always prevails)
    for due in DUE_BY_RE.finditer(text):
        dt = _first_date_after(text, due.end(), 45)
        if dt:
            facts.stated_due_date = dt
            break
    w = WITHIN_DAYS_RE.search(text)
    if w:
        raw = w.group(1).lower()
        facts.stated_days = int(raw) if raw.isdigit() else WORD_NUM.get(raw)
        facts.stated_working_days = bool(w.group(2))

    facts.financial_years = _dedupe(re.sub(r"\s", "", x).replace("–", "-") for x in FY_RE.findall(text))
    facts.assessment_years = _dedupe(re.sub(r"\s", "", x).replace("–", "-") for x in AY_RE.findall(text))
    facts.sections = _dedupe(re.sub(r"\s", "", s) for s in SECTION_RE.findall(text))[:15]
    facts.rules = _dedupe(re.sub(r"\s", "", r) for r in RULE_RE.findall(text))[:10]

    amounts = []
    for a in AMOUNT_RE.finditer(text):
        try:
            v = parse_amount(a.group(1))
        except ValueError:
            continue
        if v > 0:
            amounts.append(v)
    facts.amounts = amounts
    facts.largest_amount = max(amounts) if amounts else None
    facts.candidate_issues = extract_issue_paragraphs(text)
    return facts
