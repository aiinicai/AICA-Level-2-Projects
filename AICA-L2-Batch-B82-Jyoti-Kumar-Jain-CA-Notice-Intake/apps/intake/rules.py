"""Rule-based extraction from notice text (no AI). Every value carries its page and the matched text.

Never invents anything: a field that is not found is simply absent. Dates found here
are suggestions; a partner confirms limitation dates.
"""
import datetime as dt
import re
from collections import Counter
from decimal import Decimal, InvalidOperation

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                      "dec"], start=1)}
D_NUM = r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})"
D_TXT = r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})[,.]?\s+(\d{4})"
D_US = r"([A-Za-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})"
DATE_RE = re.compile(f"(?:{D_NUM})|(?:{D_TXT})|(?:{D_US})")

PAN_RE = re.compile(r"\b([A-Z]{5}[0-9]{4}[A-Z])\b")
DIN_RES = [
    re.compile(r"\b(ITBA/[A-Z0-9]{2,6}/[A-Z]/[A-Za-z0-9().]+/\d{4}-\d{2}/\d{6,12}(?:\(\d\))?)"),
    re.compile(r"(?:DIN|Document\s+Identification\s+Number)\s*(?:&\s*Letter\s*No\.?)?\s*[:\-]?\s*([A-Z0-9][A-Z0-9/().\-]{9,80})",
               re.I),
]
_SEC = r"(\d{2,3}[A-Z]{0,3}(?:\s*\(\s*[0-9A-Za-z]{1,4}\s*\))*)"
# The section in the notice's own title wins over sections merely mentioned in the body
# (e.g. "in accordance with section 144B" inside a 148A show-cause notice).
TITLE_SECTION_RES = [
    re.compile(r"\b(?:notice|order|show[\s-]*cause(?:\s+notice)?|intimation|proceedings?)\s+(?:issued\s+)?"
               r"(?:under|u/s\.?|us)\s*(?:section\s*)?" + _SEC, re.I),
]
SECTION_RES = [
    re.compile(r"\bu/s\.?\s*(\d{2,3}[A-Z]{0,3}(?:\s*\(\s*[0-9A-Za-z]{1,4}\s*\))*)", re.I),
    re.compile(r"\bunder\s+section\s+(\d{2,3}[A-Z]{0,3}(?:\s*\(\s*[0-9A-Za-z]{1,4}\s*\))*)", re.I),
    re.compile(r"\bsection\s+(\d{2,3}[A-Z]{0,3}(?:\s*\(\s*[0-9A-Za-z]{1,4}\s*\))*)", re.I),
]
AY_RE = re.compile(r"(?:A\.\s?Y\.?|\bAY\b|Assessment\s+Year)\s*[:\-]?\s*(\d{4})\s*[-–/]\s*(\d{2,4})", re.I)
TY_RE = re.compile(r"Tax\s+Year\s*[:\-]?\s*(\d{4})\s*[-–/]\s*(\d{2,4})", re.I)
BLOCK_RE = re.compile(r"block\s+period\s*(?:of|from|:)?\s*([0-9\-– to/A.Y.]{9,40})", re.I)
ACT_RE = re.compile(r"Income[\s-]*tax\s+Act,?\s*(1961|2025)", re.I)
AMOUNT_RE = re.compile(r"(?:Rs\.?|₹|INR)\s*([0-9][0-9,]*(?:\.\d{1,2})?)", re.I)
TIME_RE = re.compile(r"(\d{1,2})[:.](\d{2})\s*(A\.?M\.?|P\.?M\.?|hrs|hours)?", re.I)
AUTH_RE = re.compile(r"((?:Addl\.?|Additional|Joint|Dy\.?|Deputy|Asst\.?|Assistant|Principal)?\s*"
                     r"(?:Commissioner|CIT|ACIT|DCIT|JCIT|ITO|Income[\s-]*tax\s+Officer|Assessing\s+Officer|NFAC|"
                     r"National\s+Faceless)[^\n]{0,80})", re.I)
WARD_RE = re.compile(r"((?:Ward|Circle|Range)\s*[-:]?\s*[0-9A-Za-z()/ ,-]{1,40})", re.I)

LABELS = {
    "notice_date": re.compile(r"\b(?:dated|date\s+of\s+(?:notice|issue)|date)\s*[:\-]?\s*$", re.I),
    "service_date": re.compile(r"(?:date\s+of\s+service|served\s+on)\s*[:\-]?\s*$", re.I),
    "stated_deadline": re.compile(r"(?:on\s+or\s+before|not\s+later\s+than|latest\s+by|by|before|within\s+.*?till|"
                                  r"due\s+date(?:\s+of\s+compliance)?|response\s+due)\s*[:\-]?\s*$", re.I),
    "hearing_at": re.compile(r"(?:hearing|appear|attend|personal\s+hearing)[^.\n]{0,60}?\bon\s*$", re.I),
}

NOTICE_MARKERS = [r"\bnotice\s+(?:under|u/s)", r"\border\s+(?:under|u/s)", r"\bshow[\s-]+cause", r"\bITBA\b",
                  r"\bDIN\b", r"Document\s+Identification\s+Number", r"Assessing\s+Officer", r"Income[\s-]*tax\s+Department",
                  r"\bu/s\.?\s*\d", r"\bNFAC\b", r"National\s+Faceless", r"Government\s+of\s+India"]
NON_NOTICE_MARKERS = [r"\bpanchnama\b", r"\binventory\b", r"\bannexure\s*[-–]?\s*[A-Z]\b", r"statement\s+(?:recorded|on\s+oath)",
                      r"\bledger\b", r"bank\s+statement", r"statement\s+of\s+account", r"balance\s+sheet",
                      r"profit\s+(?:and|&)\s+loss", r"working\s+papers?", r"\bseized\b.*\bmaterial\b"]

CATEGORIES = [  # (category, section prefixes)
    ("SEARCH", ["153A", "153C", "153D", "158B", "132", "132A", "132(4)"]),
    ("REASSESSMENT", ["148A", "148", "147"]),
    ("SCRUTINY", ["143(2)", "142(1)", "143(3)", "144", "142(2)", "143"]),
    ("PENALTY", ["270A", "270AA", "271", "271A", "271AAB", "271AAC", "272A", "274"]),
    ("DEMAND", ["156", "220", "221", "226"]),
    ("RECTIFICATION", ["154", "155"]),
    ("APPEAL", ["246A", "250", "251", "253", "254", "260A"]),
]


def _date(m):
    try:
        if m.group(1):
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        elif m.group(4):
            d, mo, y = int(m.group(4)), MONTHS.get(m.group(5)[:3].lower()), int(m.group(6))
        else:
            mo, d, y = MONTHS.get(m.group(7)[:3].lower()), int(m.group(8)), int(m.group(9))
        if not mo:
            return None
        return dt.date(y, mo, d)
    except (ValueError, TypeError):
        return None


def _snippet(text, start, end, pad=40):
    return " ".join(text[max(0, start - pad): min(len(text), end + pad)].split())


def _field(value, page, text, start, end):
    return {"value": value, "page": page, "text": _snippet(text, start, end), "source": "rule"}


def normalise_section(raw):
    return re.sub(r"\s+", "", raw).upper().replace("(B)", "(b)").replace("(A)", "(a)")


def _norm_ay(a, b):
    a = int(a)
    b = int(b[-2:])
    if (a + 1) % 100 != b:
        return None
    return f"{a}-{b:02d}"


def extract_fields(pages):
    """pages: list of page texts. Returns dict of fields."""
    out = {}
    pans = Counter()
    pan_first = {}
    for pno, text in enumerate(pages, start=1):
        for m in PAN_RE.finditer(text):
            pans[m.group(1)] += 1
            pan_first.setdefault(m.group(1), (pno, text, m.start(), m.end()))
        if "din" not in out:
            for rx in DIN_RES:
                m = rx.search(text)
                if m:
                    out["din"] = _field(m.group(1).rstrip(".,;"), pno, text, m.start(), m.end())
                    break
        if "section" not in out:
            for rx in TITLE_SECTION_RES:
                m = rx.search(text)
                if m:
                    out["section"] = _field(normalise_section(m.group(1)), pno, text, m.start(), m.end())
                    break
    if "section" not in out:
        for pno, text in enumerate(pages, start=1):
            for rx in SECTION_RES:
                m = rx.search(text)
                if m:
                    out["section"] = _field(normalise_section(m.group(1)), pno, text, m.start(), m.end())
                    break
            if "section" in out:
                break
    for pno, text in enumerate(pages, start=1):
        if "act" not in out:
            m = ACT_RE.search(text)
            if m:
                out["act"] = _field("IT" + m.group(1), pno, text, m.start(), m.end())
        if "assessment_year" not in out:
            for m in AY_RE.finditer(text):
                ay = _norm_ay(m.group(1), m.group(2))
                if ay:
                    out["assessment_year"] = _field(ay, pno, text, m.start(), m.end())
                    break
        if "tax_year" not in out:
            m = TY_RE.search(text)
            if m and _norm_ay(m.group(1), m.group(2)):
                out["tax_year"] = _field(_norm_ay(m.group(1), m.group(2)), pno, text, m.start(), m.end())
        if "block_period" not in out:
            m = BLOCK_RE.search(text)
            if m:
                out["block_period"] = _field(" ".join(m.group(1).split()).strip(" -"), pno, text, m.start(), m.end())
        _labelled_dates(out, pno, text)
        if "authority_text" not in out:
            m = AUTH_RE.search(text)
            if m:
                out["authority_text"] = _field(" ".join(m.group(1).split())[:120], pno, text, m.start(), m.end())
        if "ward" not in out:
            m = WARD_RE.search(text)
            if m:
                out["ward"] = _field(" ".join(m.group(1).split()).strip(" ,-")[:60], pno, text, m.start(), m.end())
        _amounts(out, pno, text)
        if "name" not in out:
            m = re.search(r"^\s*To,?\s*\n\s*([^\n]{3,80})", text, re.M | re.I) or \
                re.search(r"\bName(?:\s+of\s+(?:the\s+)?assessee)?\s*[:\-]\s*([^\n]{3,80})", text, re.I)
            if m:
                name = re.sub(r"^(?:M/s\.?|Mr\.?|Mrs\.?|Ms\.?|Shri|Smt\.?)\s+", "", m.group(1).strip(), flags=re.I)
                out["name"] = _field(name.strip(" ,."), pno, text, m.start(), m.end())
    if pans:
        best = pans.most_common(1)[0][0]
        pno, text, s, e = pan_first[best]
        out["pan"] = _field(best, pno, text, s, e)
        if len(pans) > 1:
            out["other_pans"] = {"value": [p for p in pans if p != best], "page": None, "text": "", "source": "rule"}
    if "notice_date" not in out:  # fall back to the first date on page 1
        if pages:
            m = DATE_RE.search(pages[0])
            if m and _date(m):
                out["notice_date"] = _field(_date(m).isoformat(), 1, pages[0], m.start(), m.end())
    qs = questions(pages)
    if qs:
        out["questions"] = {"value": qs, "page": qs[0]["page"], "text": "", "source": "rule"}
    return out


_Q_START = re.compile(r"^\s*\(?(\d{1,2}|[a-z]|[ivx]{1,4})[.)]\s+(\S.*)$")


def questions(pages):
    """Numbered items of a questionnaire, verbatim. Needs at least two items numbered 1, 2, ...
    in sequence; continuation lines are joined to the item above. Lines that look like headers
    (DIN, PAN, dates) end an item."""
    items, cur = [], None
    for pno, text in enumerate(pages, start=1):
        for line in text.splitlines():
            m = _Q_START.match(line)
            if m and m.group(1).isdigit() and int(m.group(1)) == len(items) + 1:
                cur = {"number": m.group(1), "text": m.group(2).strip(), "page": pno}
                items.append(cur)
                continue
            if cur is None:
                continue
            stripped = line.strip()
            if not stripped or re.match(r"^(?:DIN|PAN|Yours|Signature|\(.*Officer)", stripped, re.I) \
                    or len(cur["text"]) > 1500:
                cur = None
                continue
            cur["text"] = (cur["text"] + " " + stripped)[:2000]
    return items if len(items) >= 2 else []


def _labelled_dates(out, pno, text):
    for m in DATE_RE.finditer(text):
        d = _date(m)
        if not d:
            continue
        before = text[max(0, m.start() - 70): m.start()]
        for key, rx in LABELS.items():
            if key in out or not rx.search(before):
                continue
            if key == "hearing_at":
                after = text[m.end(): m.end() + 40]
                t = TIME_RE.search(after)
                hh = mm = 0
                if t:
                    hh, mm = int(t.group(1)), int(t.group(2))
                    ampm = (t.group(3) or "").lower().replace(".", "")
                    if ampm.startswith("pm") and hh < 12:
                        hh += 12
                value = f"{d.isoformat()}T{hh:02d}:{mm:02d}" if hh < 24 and mm < 60 else d.isoformat()
                out[key] = _field(value, pno, text, m.start(), m.end())
            else:
                out[key] = _field(d.isoformat(), pno, text, m.start(), m.end())
            break


def _amounts(out, pno, text):
    for m in AMOUNT_RE.finditer(text):
        try:
            amt = Decimal(m.group(1).replace(",", ""))
        except InvalidOperation:
            continue
        ctx = text[max(0, m.start() - 120): m.end() + 40].lower()
        key = "penalty_amount" if "penalty" in ctx else ("demand_amount" if re.search(r"demand|payable|outstanding", ctx)
                                                         else None)
        if key and (key not in out or Decimal(out[key]["value"]) < amt):
            out[key] = _field(str(amt), pno, text, m.start(), m.end())


def category_for(section):
    if not section:
        return ""
    s = section.upper()
    for cat, prefixes in CATEGORIES:
        for p in prefixes:
            if s == p.upper() or (s.startswith(p.upper()) and not s[len(p):len(p) + 1].isalnum()):
                return cat
    return "OTHER"


def classify(pages):
    """NOTICE, NOT_A_NOTICE or UNCERTAIN. Only a clear non-notice (no notice markers at all and
    at least one seized-material / working-paper marker) is stopped."""
    text = "\n".join(pages)
    notice = sum(1 for p in NOTICE_MARKERS if re.search(p, text, re.I))
    other = sum(1 for p in NON_NOTICE_MARKERS if re.search(p, text, re.I))
    if notice:
        return "NOTICE"
    if other:
        return "NOT_A_NOTICE"
    return "UNCERTAIN"
