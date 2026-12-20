"""
Read figures from the documents downloaded from the income-tax e-filing portal:

* the ITR JSON (the return as filed),
* the ITR-V acknowledgement PDF (the return as filed, fewer heads),
* the intimation under section 143(1) PDF (both columns: as filed and as processed).

Portal PDFs are password-protected. The password is the PAN in lower case
followed by the date of birth / incorporation as DDMMYYYY (for example
abcde1234f01011980). The PAN and date of birth are used only in memory to open
the file; they are never written to disk or to a log.
"""
from __future__ import annotations

import io
import json
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, Iterable, List, Optional, Tuple

from .core import HEAD_KEYS, _blank

# ---------------------------------------------------------------------------
# Passwords and PDF text
# ---------------------------------------------------------------------------
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")


class PdfPasswordError(Exception):
    """The PDF could not be opened with the passwords tried."""


def valid_pan(pan: str) -> bool:
    return bool(PAN_RE.match((pan or "").strip().upper()))


def mask_pan(pan: str) -> str:
    """ABCDE1234F -> ABXXXXXX4F. Only the masked form is ever saved."""
    p = (pan or "").strip().upper()
    return p[:2] + "X" * 6 + p[-2:] if len(p) == 10 else ""


def password_candidates(pan: str = "", dob: Optional[date] = None, extra: str = "") -> List[str]:
    out = []
    if extra:
        out.append(extra)
    if pan and dob:
        d = dob.strftime("%d%m%Y")
        out += [pan.strip().lower() + d, pan.strip().upper() + d]
    out.append("")   # file may not be encrypted
    seen, uniq = set(), []
    for p in out:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


def pdf_text(data: bytes, passwords: Iterable[str]) -> str:
    """Return the text of a PDF, row by row, trying each password in turn."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    used = ""
    if reader.is_encrypted:
        for pw in passwords:
            try:
                if reader.decrypt(pw):
                    used = pw
                    break
            except Exception:   # wrong password or unsupported cipher
                continue
        else:
            raise PdfPasswordError("Could not open the PDF. Check the PAN and date of birth, "
                                   "or type the password.")
    # pdfplumber keeps each table row on one line, which the parsers rely on.
    try:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(data), password=used) as pdf:
            text = "\n".join((pg.extract_text() or "") for pg in pdf.pages)
        if len(text.strip()) > 50:
            return text
    except Exception:
        pass
    return "\n".join((page.extract_text(extraction_mode="layout") or "") for page in reader.pages)


# ---------------------------------------------------------------------------
# Number helpers
# ---------------------------------------------------------------------------
NUM_RE = re.compile(r"(?:(?<=\s)|^)(-?)(\d[\d,]*(?:\.\d+)?)(?![\w/])")


def _amounts(line: str) -> List[float]:
    """Amounts on a line, ignoring small serial numbers like '6' or '7a' at the start
    and section numbers inside the label (87A, 234A, 143(1) ...)."""
    # Remove section references so '234A' or '87A' are not read as amounts.
    line = re.sub(r"\(\s*\d+\s*[-+]\s*\d+\s*\)", " ", line)        # formulas like (6-7)
    line = re.sub(r"\(-\)\s*", "-", line)                               # (-) 7,400 -> -7,400
    line = re.sub(r"\(\+\)\s*", "", line)
    line = re.sub(r"\b(?:u/?s|section|sec\.?)\s*[\dA-Z()/]+", " ", line, flags=re.I)
    line = re.sub(r"\b\d{2,3}[A-Z]{1,2}\b", " ", line)
    line = re.sub(r"\bVI-?A\b", " ", line, flags=re.I)
    line = re.sub(r"(?:Rs\.?|₹)\s*", " ", line)
    vals = []
    for sign, digits in NUM_RE.findall(line):
        v = float(digits.replace(",", ""))
        vals.append(-v if sign else v)
    return vals


# ---------------------------------------------------------------------------
# Line labels: (head, regex). Order matters: more specific labels first.
# ---------------------------------------------------------------------------
INTIMATION_LABELS: List[Tuple[str, str]] = [
    ("gross_total_income", r"gross\s+total\s+income"),
    ("deductions_via", r"deductions?\s+(?:under|u/s)?\s*(?:chapter|ch\.?)\s*-?\s*vi-?a|total\s+deductions"),
    ("tax_on_total_income", r"tax\s+(?:payable\s+)?on\s+total\s+income"),
    ("total_income", r"\btotal\s+income\b"),
    ("total_tax", r"total\s+tax\s*,?\s*surcharge\s+and\s+cess|net\s+tax\s+liability|gross\s+tax\s+liability"),
    ("rebate", r"^\W*\d*\W*\s*rebate"),
    ("cess", r"(?:health\s+and\s+)?education\s+cess|^\W*\d*\W*\s*cess\b"),
    ("interest_on_refund", r"244\s*A"),
    ("interest_234a", r"234\s*A"),
    ("interest_234b", r"234\s*B"),
    ("interest_234c", r"234\s*C"),
    ("fee_234f", r"234\s*F"),
    ("advance_tax", r"advance\s+tax"),
    ("self_assessment_tax", r"self[\s-]+assessment\s+tax"),
    ("tcs", r"\btcs\b|tax\s+collected\s+at\s+source"),
    ("tds", r"\btds\b|tax\s+deducted\s+at\s+source"),
    ("_refund", r"^\W*\d*\W*\s*(?:net\s+)?(?:amount\s+)?refund"),
    ("_payable", r"^\W*\d*\W*\s*(?:net\s+)?(?:amount|tax|demand)\s+payable\s*$|^\W*\d*\W*\s*(?:net\s+)?(?:amount|tax|demand)\s+payable\s+[\d(₹R-]"),
]

ITRV_LABELS: List[Tuple[str, str]] = [
    ("gross_total_income", r"gross\s+total\s+income"),
    ("deductions_via", r"total\s+deductions|deductions?\s+under\s+chapter"),
    ("total_income", r"^\W*\d*\W*\s*total\s+income"),
    ("total_tax", r"net\s+tax\s+payable"),
    ("_interest_fee", r"interest\s+and\s+fee\s+payable"),
    ("_taxes_paid", r"^\W*\d*\W*\s*taxes\s+paid"),
    ("_payable_refundable", r"tax\s+payable\s*/?\s*\(?-?\)?\s*refundable|payable\s*/\s*\(?-?\)?\s*refundable"),
]


@dataclass
class ReadResult:
    kind: str                      # "intimation", "itrv" or "json"
    filed: Dict[str, float] = field(default_factory=dict)
    processed: Dict[str, float] = field(default_factory=dict)
    assessment_year: str = ""
    itr_form: str = ""
    date_filed: str = ""
    pan_masked: str = ""
    # Held in memory only, to open the intimation PDF; never saved.
    pan: str = field(default="", repr=False)
    dob: Optional[date] = field(default=None, repr=False)
    found: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


def _meta(text: str, res: ReadResult) -> None:
    m = re.search(r"assessment\s+year\s*:?\s*(\d{4})\s*-\s*(\d{2,4})", text, re.I)
    if m:
        res.assessment_year = f"{m.group(1)}-{m.group(2)[-2:]}"
    m = re.search(r"\bITR\s*-?\s*([1-7])\b", text)
    if m:
        res.itr_form = f"ITR-{m.group(1)}"
    m = re.search(r"(?:date\s+of\s+filing|filed\s+on|e-?filing\s+date)[^\d]{0,20}(\d{1,2})[-/.](\d{1,2}|[A-Za-z]{3})[-/.](\d{4})", text, re.I)
    if m:
        d, mo, y = m.groups()
        months = "jan feb mar apr may jun jul aug sep oct nov dec".split()
        mo = f"{months.index(mo.lower()[:3]) + 1:02d}" if mo.isalpha() else f"{int(mo):02d}"
        res.date_filed = f"{y}-{mo}-{int(d):02d}"
    m = re.search(r"\b([A-Z]{5}[0-9]{4}[A-Z])\b", text)
    if m:
        res.pan_masked = mask_pan(m.group(1))


def parse_intimation_text(text: str) -> ReadResult:
    """Two-column intimation: each row has 'as provided by taxpayer' and
    'as computed under section 143(1)'. The last two amounts on a row are used."""
    res = ReadResult("intimation", _blank(), _blank())
    _meta(text, res)
    refund = {"f": 0.0, "p": 0.0}
    payable = {"f": 0.0, "p": 0.0}
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        for head, pat in INTIMATION_LABELS:
            if re.search(pat, line, re.I):
                nums = _amounts(line)
                if len(nums) < 2:
                    break
                f, p = nums[-2], nums[-1]
                if head == "_refund":
                    refund = {"f": abs(f), "p": abs(p)}
                elif head == "_payable":
                    payable = {"f": abs(f), "p": abs(p)}
                elif head not in res.found:
                    res.filed[head], res.processed[head] = f, p
                    res.found.append(head)
                break
    if refund["f"] or refund["p"] or payable["f"] or payable["p"]:
        res.filed["refund"] = refund["f"] - payable["f"]
        res.processed["refund"] = refund["p"] - payable["p"]
        res.found.append("refund")
    else:
        res.notes.append("Refund / payable row not found: enter it on the Entry screen.")
    missing = [h for h in ("gross_total_income", "total_income", "tds") if h not in res.found]
    if missing:
        res.notes.append("Not found in the intimation: " + ", ".join(missing))
    return res


def parse_itrv_text(text: str) -> ReadResult:
    """ITR-V acknowledgement: one amount per row (the last amount on the line)."""
    res = ReadResult("itrv", _blank())
    _meta(text, res)
    extra = {}
    for raw in text.splitlines():
        line = raw.strip()
        for head, pat in ITRV_LABELS:
            if re.search(pat, line, re.I):
                nums = _amounts(line)
                if not nums:
                    break
                v = nums[-1]
                if head.startswith("_"):
                    extra.setdefault(head, v)
                elif head not in res.found:
                    res.filed[head] = v
                    res.found.append(head)
                break
    if "_payable_refundable" in extra:
        # ITR-V shows (+) payable / (-) refundable; IntimationCheck uses + refund / - payable.
        res.filed["refund"] = -extra["_payable_refundable"]
        res.found.append("refund")
    if "_interest_fee" in extra and extra["_interest_fee"]:
        res.notes.append(f"ITR-V shows interest and fee of Rs {extra['_interest_fee']:,.0f} in total; "
                         "upload the ITR JSON to split it into 234A / 234B / 234C / 234F.")
    if "_taxes_paid" in extra:
        res.notes.append(f"ITR-V shows taxes paid of Rs {extra['_taxes_paid']:,.0f} in total; "
                         "upload the ITR JSON to split it into TDS / TCS / advance / self-assessment tax.")
        res.filed["tds"] = extra["_taxes_paid"]
        res.found.append("tds")
    return res


# ---------------------------------------------------------------------------
# ITR JSON (schema used by the income-tax utilities for ITR-1 to ITR-7)
# ---------------------------------------------------------------------------
JSON_KEYS: Dict[str, List[str]] = {
    "gross_total_income": ["GrossTotIncome", "GrossTotalIncome"],
    "deductions_via": ["TotalChapVIADeductions", "DeductionsUnderScheduleVIA", "TotalChapVIADeductn"],
    "total_income": ["TotalIncome"],
    "tax_on_total_income": ["TaxPayableOnTotInc", "TotalTaxPayable", "TaxPayableOnTI"],
    "rebate": ["Rebate87A"],
    "cess": ["EducationCess", "HealthEduCess"],
    "total_tax": ["GrossTaxLiability", "GrossTaxPayable", "NetTaxLiability"],
    "tds": ["TDS", "TotalTDS"],
    "tcs": ["TCS", "TotalTCS"],
    "advance_tax": ["AdvanceTax"],
    "self_assessment_tax": ["SelfAssessmentTax"],
    "interest_234a": ["IntrstPayUs234A", "IntrstPayUs234a"],
    "interest_234b": ["IntrstPayUs234B", "IntrstPayUs234b"],
    "interest_234c": ["IntrstPayUs234C", "IntrstPayUs234c"],
    "fee_234f": ["LateFilingFee234F", "LateFilingFee"],
}


def _bfs_find(obj, names: List[str]) -> Optional[float]:
    """Shallowest numeric value under any of the given keys (summary figures sit
    higher in the tree than schedule rows)."""
    queue = [obj]
    while queue:
        nxt = []
        for node in queue:
            if isinstance(node, dict):
                for n in names:
                    v = node.get(n)
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        return float(v)
                nxt.extend(v for v in node.values() if isinstance(v, (dict, list)))
            elif isinstance(node, list):
                nxt.extend(v for v in node if isinstance(v, (dict, list)))
        queue = nxt
    return None


def _bfs_str(obj, names: List[str]) -> str:
    queue = [obj]
    while queue:
        nxt = []
        for node in queue:
            if isinstance(node, dict):
                for n in names:
                    v = node.get(n)
                    if isinstance(v, (str, int)) and not isinstance(v, bool) and str(v).strip():
                        return str(v)
                nxt.extend(v for v in node.values() if isinstance(v, (dict, list)))
            elif isinstance(node, list):
                nxt.extend(v for v in node if isinstance(v, (dict, list)))
        queue = nxt
    return ""


def parse_itr_json(data: bytes) -> ReadResult:
    doc = json.loads(data.decode("utf-8-sig"))
    res = ReadResult("json", _blank())
    for head, names in JSON_KEYS.items():
        v = _bfs_find(doc, names)
        if v is not None:
            res.filed[head] = v
            res.found.append(head)
    refund = _bfs_find(doc, ["RefundDue"]) or 0.0
    payable = _bfs_find(doc, ["BalTaxPayable"]) or 0.0
    res.filed["refund"] = refund - payable
    res.found.append("refund")

    ay = _bfs_str(doc, ["AssessmentYear"])
    if re.fullmatch(r"\d{4}", ay):
        ay = f"{ay}-{(int(ay) + 1) % 100:02d}"
    res.assessment_year = ay
    form = _bfs_str(doc, ["FormName"])
    if not form:
        top = doc.get("ITR", doc) if isinstance(doc, dict) else {}
        form = next((k for k in top if re.fullmatch(r"ITR\d", k)), "") if isinstance(top, dict) else ""
    m = re.search(r"(\d)", form or "")
    res.itr_form = f"ITR-{m.group(1)}" if m else ""
    pan = _bfs_str(doc, ["PAN"]).strip().upper()
    res.pan_masked = mask_pan(pan)
    res.pan = pan if valid_pan(pan) else ""
    dob = _bfs_str(doc, ["DOB", "DateOfBirth", "DateOfFormation", "DateOfIncorporation"])[:10]
    try:
        res.dob = date.fromisoformat(dob) if dob else None
    except ValueError:
        res.dob = None
    res.date_filed = _bfs_str(doc, ["Date", "DateOfFiling"])[:10]
    return res


# ---------------------------------------------------------------------------
# One entry point for the app
# ---------------------------------------------------------------------------
def read_filed(name: str, data: bytes, passwords: Iterable[str]) -> ReadResult:
    if name.lower().endswith(".json"):
        return parse_itr_json(data)
    return parse_itrv_text(pdf_text(data, list(passwords)))


def read_intimation(data: bytes, passwords: Iterable[str]) -> ReadResult:
    return parse_intimation_text(pdf_text(data, list(passwords)))


def merge(filed: Optional[ReadResult], intimation: Optional[ReadResult]) -> Dict[str, object]:
    """Combine the readers into the fields of a Case.
    Filed figures: ITR JSON / ITR-V first, then the intimation's 'as provided' column.
    Processed figures: the intimation's 'as computed' column."""
    f, p = _blank(), _blank()
    meta = {"assessment_year": "", "itr_form": "", "date_filed": "", "pan_masked": ""}
    notes: List[str] = []
    if intimation:
        for k in HEAD_KEYS:
            f[k] = intimation.filed.get(k, 0.0)
            p[k] = intimation.processed.get(k, 0.0)
        notes += intimation.notes
        for m in meta:
            meta[m] = getattr(intimation, m) or meta[m]
    if filed:
        for k in filed.found:
            f[k] = filed.filed[k]
        notes += filed.notes
        for m in meta:
            meta[m] = getattr(filed, m) or meta[m]
        if intimation:
            for k in filed.found:
                if k in intimation.found and abs(filed.filed[k] - intimation.filed[k]) > 10:
                    notes.append(f"{k}: the return shows {filed.filed[k]:,.0f} but the intimation's "
                                 f"'as provided' column shows {intimation.filed[k]:,.0f}. Check which is right.")
    return {"filed": f, "processed": p, "notes": notes, **meta}


def json_passwords(files) -> List[str]:
    """PDF passwords built from the PAN and date of birth inside any ITR JSON among
    (name, bytes) files. Used in memory only."""
    out: List[str] = []
    for name, data in files:
        if name.lower().endswith(".json"):
            try:
                r = parse_itr_json(data)
            except Exception:
                continue
            if r.pan and r.dob:
                out += [p for p in password_candidates(r.pan, r.dob) if p and p not in out]
    return out
