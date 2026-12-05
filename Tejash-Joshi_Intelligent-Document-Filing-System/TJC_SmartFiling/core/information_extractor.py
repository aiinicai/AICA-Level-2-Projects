"""Deterministic extraction of dates, numbers, identifiers and periods from document text.
Nothing is guessed: a field that cannot be read stays None."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from utils.date_utils import find_dates, parse_period_month
from utils.validation_utils import digits_only, find_gstins, find_pans, find_tans

BANKS = [
    ("STATE BANK OF INDIA", "SBI"), ("SBI", "SBI"), ("HDFC BANK", "HDFC"), ("HDFC", "HDFC"), ("ICICI", "ICICI"),
    ("AXIS BANK", "AXIS"), ("KOTAK MAHINDRA", "KOTAK"), ("KOTAK", "KOTAK"), ("BANK OF BARODA", "BOB"),
    ("PUNJAB NATIONAL BANK", "PNB"), ("CANARA BANK", "CANARA"), ("UNION BANK OF INDIA", "UNION"),
    ("IDBI", "IDBI"), ("YES BANK", "YES"), ("INDUSIND", "INDUSIND"), ("BANK OF INDIA", "BOI"),
    ("CENTRAL BANK OF INDIA", "CBI"), ("FEDERAL BANK", "FEDERAL"), ("RBL BANK", "RBL"), ("INDIAN BANK", "INDIANBANK"),
    ("INDIAN OVERSEAS BANK", "IOB"), ("UCO BANK", "UCO"), ("BANDHAN BANK", "BANDHAN"), ("IDFC FIRST", "IDFCFIRST"),
    ("AU SMALL FINANCE", "AUSFB"), ("SARASWAT", "SARASWAT"), ("COSMOS", "COSMOS"), ("KALUPUR", "KALUPUR"),
    ("BANK OF MAHARASHTRA", "BOM"), ("SOUTH INDIAN BANK", "SIB"), ("KARNATAKA BANK", "KARNATAKA"),
    ("DCB BANK", "DCB"), ("STANDARD CHARTERED", "SCB"), ("HSBC", "HSBC"), ("CITIBANK", "CITI"),
]

_INV_NO = re.compile(
    r"(?:invoice|inv|bill|credit\s*note|debit\s*note|note|voucher)[ \t]*(?:no|number|num|#)\.?[ \t]*[:\-.#]?[ \t:\-.#]*"
    r"([A-Z0-9][A-Z0-9/\-_.]{0,29})", re.I)
_LABEL_DATE = re.compile(
    r"(?<![a-z])(invoice\s*date|inv\.?\s*date|bill\s*date|dated|date\s*of\s*invoice|document\s*date|date\s*of\s*issue|"
    r"note\s*date|notice\s*date|date\s*of\s*notice|order\s*date|date\s*of\s*order|date\s*of\s*filing|filing\s*date|"
    r"due\s*date|payment\s*date|ack(?:nowledge?ment)?\s*date|statement\s*date|date|tender\s*date|deposit\s*date)(?![a-z])\s*[:\-]?",
    re.I)
_NOT_DOC_DATE = ("due", "payment", "filing", "ack")
_AMOUNT = re.compile(r"(?<![\d.])(\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|\d+\.\d{2})(?![\d])")
_TOTAL_LBL = re.compile(r"(grand\s*total|total\s*invoice\s*value|invoice\s*(?:total|value)|total\s*amount(?:\s*after\s*tax)?|"
                        r"net\s*(?:payable|amount)|amount\s*payable|total\s*value|total)", re.I)
_ACCT = re.compile(r"(?:a/?c|account)\s*(?:no|number|num)?\.?\s*[:\-]?\s*([X\*\d][X\*\d \-]{5,24}\d)", re.I)
_PERIOD = re.compile(r"(?:period|from)\s*[:\-]?\s*(.{6,25}?)\s*(?:to|till|-|–)\s*(.{6,25}?)(?:\s|$)", re.I)
_AY = re.compile(r"assessment\s*year\s*[:\-]?\s*((?:19|20)\d{2})\s*[-–/]\s*(\d{2,4})", re.I)
_FY = re.compile(r"(?:financial\s*year|f\.?\s*y\.?)\s*[:\-]?\s*((?:19|20)\d{2})\s*[-–/]\s*(\d{2,4})", re.I)
_TAX_PERIOD = re.compile(r"(?:tax\s*period|return\s*period|period)\s*[:\-]?\s*([A-Za-z]{3,9}[\s\-,/]*(?:19|20)\d{2}|\d{1,2}\s*[/\-]\s*(?:19|20)\d{2})", re.I)
_YEAR_MONTH_PAIR = re.compile(r"(?:year)\s*[:\-]?\s*((?:19|20)\d{2})\s*[-–/]\s*\d{2,4}.{0,40}?(?:month|period)\s*[:\-]?\s*([A-Za-z]{3,9})", re.I | re.S)
_NOTICE_REF = re.compile(r"(?:reference\s*no|ref\.?\s*no|din|notice\s*no|order\s*no|arn)\.?\s*[:\-]?\s*([A-Z0-9/\-]{5,40})", re.I)


_JOINT = re.compile(r"(?i)joint\s*holder|second\s*holder|2nd\s*holder|third\s*holder|nominee|co-?\s*applicant")
_HOLDER = re.compile(r"(?i)(?:main\s*|primary\s*|first\s*)?(?:account\s*holder(?:'?s)?\s*name|a/?c\s*holder\s*name|"
                     r"customer\s*name|account\s*name|name\s*of\s*(?:the\s*)?(?:account\s*)?holder)\s*[:\-]?\s*(.+)")
_TXN_LINE = re.compile(r"\s*(\d{1,2}[/\-.]\d{1,2}[/\-.](?:\d{4}|\d{2})|\d{1,2}[\s\-][A-Za-z]{3}[\s\-](?:\d{4}|\d{2})|\d{4}-\d{2}-\d{2})(?!\d)")
# IFSC prefix -> bank code; the IFSC printed on the statement names the account's own bank
IFSC_BANKS = {"SBIN": "SBI", "HDFC": "HDFC", "ICIC": "ICICI", "UTIB": "AXIS", "KKBK": "KOTAK", "BARB": "BOB",
              "PUNB": "PNB", "CNRB": "CANARA", "UBIN": "UNION", "IBKL": "IDBI", "YESB": "YES", "INDB": "INDUSIND",
              "BKID": "BOI", "CBIN": "CBI", "FDRL": "FEDERAL", "RATN": "RBL", "IDIB": "INDIANBANK", "IOBA": "IOB",
              "UCBA": "UCO", "BDBL": "BANDHAN", "IDFB": "IDFCFIRST", "AUBL": "AUSFB", "SRCB": "SARASWAT",
              "COSB": "COSMOS", "KCCB": "KALUPUR", "MAHB": "BOM", "SIBL": "SIB", "KARB": "KARNATAKA", "DCBL": "DCB",
              "SCBL": "SCB", "HSBC": "HSBC", "CITI": "CITI"}
_IFSC = re.compile(r"(?i)\bIFS(?:C)?\s*(?:code)?\s*[:\-]?\s*([A-Z]{4})0[A-Z0-9]{6}\b")


@dataclass
class ExtractedInfo:
    doc_date: date | None = None
    doc_date_label: str = ""
    other_dates: list[tuple[str, date]] = field(default_factory=list)
    period_start: date | None = None
    period_end: date | None = None
    tax_period: date | None = None      # first day of the return month
    fy_start: int | None = None         # from explicit "Financial Year" text
    ay_start: int | None = None         # e.g. 2027 for AY 2027-28
    invoice_no: str | None = None
    invoice_nos: list[str] = field(default_factory=list)
    amount: str | None = None
    gstins: list[tuple[str, int]] = field(default_factory=list)
    pans: list[tuple[str, int]] = field(default_factory=list)
    tans: list[tuple[str, int]] = field(default_factory=list)
    bank_code: str | None = None
    account_numbers: list[str] = field(default_factory=list)   # full digits, internal only - never written to filenames
    account_last4: str | None = None
    notice_ref: str | None = None
    account_holder: str = ""            # main / first account holder on a bank statement (joint holders ignored)
    txn_months: dict = field(default_factory=dict)   # (year, month) -> number of transaction lines
    evidence: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _first_date_after(text: str, pos: int, window: int = 40):
    seg = text[pos: pos + window]
    hits = find_dates(seg)
    return hits[0].value if hits else None


def _year4(start: str, end: str) -> int:
    return int(start)


class InformationExtractor:
    def extract(self, text: str, category: str | None = None, pages: list[str] | None = None) -> ExtractedInfo:
        info = ExtractedInfo()
        t = text or ""
        info.gstins = _dedupe(find_gstins(t))
        info.pans = _dedupe(find_pans(t))
        info.tans = _dedupe(find_tans(t))
        self._dates(t, info)
        self._numbers(t, info)
        self._bank(t, info)
        self._periods(t, info)
        if category in ("bank_statement", "loan_statement"):
            self._holder(t, info)
            self._txn_months(t, info)
        if pages and len(pages) > 1:
            per_page = []
            for p in pages:
                m = _INV_NO.search(p)
                per_page.append(_clean_ref(m.group(1)) if m else None)
            info.invoice_nos = [x for x in dict.fromkeys(per_page) if x]
        elif info.invoice_no:
            info.invoice_nos = [info.invoice_no]
        m = _NOTICE_REF.search(t)
        if m:
            info.notice_ref = _clean_ref(m.group(1))
        return info

    # ---- dates ------------------------------------------------------------
    def _dates(self, t: str, info: ExtractedInfo) -> None:
        labelled: list[tuple[str, date]] = []
        for m in _LABEL_DATE.finditer(t):
            d = _first_date_after(t, m.end())
            if d:
                labelled.append((m.group(1).lower().strip(), d))
        info.other_dates = labelled
        primary = [x for x in labelled if not any(w in x[0] for w in _NOT_DOC_DATE)]
        # prefer specific labels over the bare word "date"
        specific = [x for x in primary if x[0] != "date"]
        pick = specific[0] if specific else (primary[0] if primary else None)
        if pick:
            info.doc_date, info.doc_date_label = pick[1], pick[0]
            info.evidence["doc_date"] = f"labelled '{pick[0]}'"
        else:
            # unlabelled: accept only when exactly one distinct date appears in the document header
            head_dates = {h.value for h in find_dates(t[:1500])}
            if len(head_dates) == 1:
                info.doc_date = head_dates.pop()
                info.evidence["doc_date"] = "only date in document header"
            elif head_dates:
                info.warnings.append("Several unlabelled dates found; document date not chosen")

    # ---- invoice no / amount ---------------------------------------------
    def _numbers(self, t: str, info: ExtractedInfo) -> None:
        for m in _INV_NO.finditer(t):
            ref = _clean_ref(m.group(1))
            if ref and any(ch.isdigit() for ch in ref) and ref.lower() not in ("date", "dated"):
                info.invoice_no = ref
                info.evidence["invoice_no"] = m.group(0)[:50]
                break
        best = None
        for line in t.splitlines():
            lm = _TOTAL_LBL.search(line)
            if not lm or re.search(r"sub\s*total|taxable|total\s*tax|qty|quantity", line, re.I):
                continue
            nums = _AMOUNT.findall(line[lm.end():])
            if not nums:
                continue
            val = nums[-1]
            rank = 2 if re.search(r"grand|invoice\s*(?:value|total)|after\s*tax|payable", lm.group(1), re.I) else 1
            num = float(val.replace(",", ""))
            if best is None or (rank, num) > (best[0], best[1]):
                best = (rank, num, val)
        if best:
            info.amount = best[2]

    # ---- bank ---------------------------------------------------------------
    def _bank(self, t: str, info: ExtractedInfo) -> None:
        up = t.upper()
        head = up[:3000]
        m = _IFSC.search(t[:4000])
        if m and m.group(1).upper() in IFSC_BANKS:
            info.bank_code = IFSC_BANKS[m.group(1).upper()]
        else:
            # the bank named first in the header (not the first in this list: narrations mention other banks)
            pos = []
            for name, code in BANKS:
                mm = re.search(r"(?<![A-Z])" + re.escape(name) + r"(?![A-Z])", head)
                if mm:
                    pos.append((mm.start(), -len(name), code))
            if pos:
                info.bank_code = min(pos)[2]
        accts = []
        for m in _ACCT.finditer(t):
            raw = m.group(1)
            d = digits_only(raw)
            if 6 <= len(d) <= 20 or ("X" in raw.upper() or "*" in raw) and len(d) >= 4:
                accts.append(raw.strip())
        full = [digits_only(a) for a in accts if "X" not in a.upper() and "*" not in a and len(digits_only(a)) >= 9]
        info.account_numbers = list(dict.fromkeys(full))
        if accts:
            # masked numbers (027XXXXXXXX026): only the digits after the mask are the real last digits
            tail = re.split(r"[Xx*]+", accts[0])[-1]
            info.account_last4 = digits_only(tail)[-4:] or digits_only(accts[0])[-4:]

    def _holder(self, t: str, info: ExtractedInfo) -> None:
        """Main account holder. Joint / second holders and nominees are never taken."""
        for line in t[:4000].splitlines():
            if _JOINT.search(line):
                continue
            m = _HOLDER.search(line)
            if m:
                name = re.split(r"\s{3,}|\t|\b(?:address|customer\s*id|a/?c\s*no|account\s*no)\b",
                                m.group(1), flags=re.I)[0]
                name = name.strip(" :.-,")
                if len(name) >= 3:
                    info.account_holder = name
                    return

    def _txn_months(self, t: str, info: ExtractedInfo) -> None:
        """Count transaction lines (lines that start with a date) per month, inside the statement period if known."""
        counts: dict = {}
        for line in t.splitlines():
            m = _TXN_LINE.match(line)
            if not m:
                continue
            hits = find_dates(m.group(1))
            if not hits:
                continue
            d = hits[0].value
            if info.period_start and info.period_end and not (info.period_start <= d <= info.period_end):
                continue
            counts[(d.year, d.month)] = counts.get((d.year, d.month), 0) + 1
        info.txn_months = counts

    # ---- periods / FY / AY -----------------------------------------------------
    def _periods(self, t: str, info: ExtractedInfo) -> None:
        for m in _PERIOD.finditer(t[:4000]):
            a = find_dates(m.group(1))
            b = find_dates(m.group(2))
            if a and b and a[0].value <= b[0].value:
                info.period_start, info.period_end = a[0].value, b[0].value
                info.evidence["period"] = m.group(0)[:60]
                break
        m = _AY.search(t)
        if m:
            info.ay_start = int(m.group(1))
            info.evidence["ay"] = m.group(0)[:40]
        m = _FY.search(t)
        if m:
            info.fy_start = int(m.group(1))
            info.evidence["fy"] = m.group(0)[:40]
        m = _TAX_PERIOD.search(t[:4000])
        if m:
            d = parse_period_month(m.group(1))
            if d:
                info.tax_period = d
                info.evidence["tax_period"] = m.group(0)[:40]
        if info.tax_period is None:
            m = _YEAR_MONTH_PAIR.search(t[:4000])
            if m:
                d = parse_period_month(f"{m.group(2)} {m.group(1)}")
                if d:
                    # "Year 2026-27, Period December" -> December belongs to calendar year by FY rule
                    fy = int(m.group(1))
                    yr = fy if d.month >= 4 else fy + 1
                    info.tax_period = date(yr, d.month, 1)
                    info.evidence["tax_period"] = m.group(0)[:50].replace("\n", " ")


def _clean_ref(s: str) -> str:
    return s.strip(" .:-_/").upper()[:30]


def _dedupe(items: list[tuple[str, int]]) -> list[tuple[str, int]]:
    seen = set()
    out = []
    for v, p in items:
        if v not in seen:
            seen.add(v)
            out.append((v, p))
    return out
