"""Reference-range parsing and flag computation.

Handles: "13.0 - 17.0", "< 200", "> 40", "Up to 5.0", "Less than 5", multi-tier text
(Desirable / Borderline / High), and sex- or age-specific ranges (the tier matching the
patient is kept and the original text is preserved).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?"


def parse_number(s: str) -> Optional[float]:
    s = s.strip()
    if not s:
        return None
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", s):
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


@dataclass
class ParsedRange:
    low: Optional[float] = None
    high: Optional[float] = None
    low_inc: bool = True
    high_inc: bool = True
    text: str = ""
    kind: str = "none"          # none | range | upper | lower | tiers | segments | qualitative | text
    tiers: list[dict[str, Any]] = field(default_factory=list)
    note: str = ""
    ambiguous: bool = False     # sex/age specific and no basis to choose
    qual_ref: str = ""          # qualitative expectation e.g. "Negative"

    @property
    def usable(self) -> bool:
        return self.low is not None or self.high is not None or bool(self.qual_ref)


def _norm(text: str) -> str:
    t = text.replace("–", "-").replace("—", "-").replace("−", "-").replace("‒", "-")
    t = t.replace("≥", ">=").replace("≤", "<=").replace(" ", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


_TIER_LABELS = (
    r"near[\s/-]*optimal(?:/above optimal)?|above optimal|optimal|desirable|borderline(?:\s+high)?|very\s+high|high|"
    r"low|normal|sufficient|insufficient|deficient|toxic|intermediate|acceptable|target|"
    r"non[\s-]*diabetic|pre[\s-]*diabetic|diabetic|increased\s+risk|high\s+risk|low\s+risk|average\s+risk|"
    r"moderate\s+risk|negative|positive|reactive|non[\s-]*reactive"
)
_TIER_RX = re.compile(r"(?<![A-Za-z])(?P<label>" + _TIER_LABELS + r")\s*(?:\((?P<paren>[^)]*)\))?\s*[:\-]?\s*(?=[<>=\d(]|up\s*to|less|more|greater)", re.I)

_DEMO_RX = re.compile(
    r"(?<![A-Za-z])(?P<label>(?:adults?\s+)?(?:fe)?males?|men|women|(?:adults?|children|child|infants?|newborns?|neonates?|pregnan\w+)|"
    r"\(\s*[MF]\s*\)|[MF](?=\s*:)|"
    r"(?:\d+(?:\.\d+)?\s*(?:-|to)\s*\d+(?:\.\d+)?|[<>]=?\s*\d+(?:\.\d+)?)\s*(?:years?|yrs?|y|months?|mos?|days?|d|weeks?|wks?)\b\.?)\s*[:\-]?",
    re.I,
)

_PRIMARY_TIERS = ("desirable", "optimal", "normal", "sufficient", "acceptable", "non-diabetic", "non diabetic",
                  "nondiabetic", "target", "low risk", "negative", "non-reactive", "non reactive", "average risk")


def _single(text: str) -> ParsedRange:
    """Parse one range expression with no labels."""
    t = _norm(text)
    pr = ParsedRange(text=text.strip())
    # strip a trailing unit-ish word so "13-17 g/dL" works (we only look at numbers)
    m = re.search(rf"(?P<a>{NUM})\s*(?:-|to)\s*(?P<b>{NUM})(?!\d)", t, re.I)
    up = re.search(rf"(?:<=?|up\s*to|upto|less\s+than|not\s+more\s+than|maximum|max\.?|below|upper\s+limit|lower\s+than|within)\s*:?\s*(?P<n>{NUM})", t, re.I)
    lo = re.search(rf"(?:>=?|greater\s+than|more\s+than|above|minimum|min\.?|not\s+less\s+than|at\s+least|over)\s*:?\s*(?P<n>{NUM})", t, re.I)
    if m and not (up and up.start() < m.start()) and not (lo and lo.start() < m.start()):
        a, b = parse_number(m.group("a")), parse_number(m.group("b"))
        if a is not None and b is not None and a <= b:
            pr.low, pr.high, pr.kind = a, b, "range"
            return pr
    if up:
        pr.high = parse_number(up.group("n"))
        op = up.group(0).lstrip()
        pr.high_inc = op.startswith("<=") or bool(re.match(r"up\s*to|upto|not\s+more|max|within", op, re.I))
        pr.kind = "upper"
        return pr
    if lo:
        pr.low = parse_number(lo.group("n"))
        op = lo.group(0).lstrip()
        pr.low_inc = op.startswith(">=") or bool(re.match(r"minimum|min|not\s+less|at\s+least", op, re.I))
        pr.kind = "lower"
        return pr
    q = re.fullmatch(r"\(?\s*(negative|non[\s-]*reactive|absent|nil|not detected|normal|clear|positive|reactive|present|trace|detected|"
                     r"pale yellow|yellow|straw|amber|\d\+)\s*\)?", t, re.I)
    if q:
        pr.kind, pr.qual_ref = "qualitative", q.group(1).strip()
        return pr
    if t:
        pr.kind = "text"
    return pr


def _age_match(label: str, age: Optional[float]) -> Optional[bool]:
    """Return True/False if the label is an age band and we can test it, else None."""
    l = _norm(label).lower()
    m = re.search(rf"(?P<a>\d+(?:\.\d+)?)\s*(?:-|to)\s*(?P<b>\d+(?:\.\d+)?)\s*(?P<u>years?|yrs?|y|months?|mos?|days?|d|weeks?|wks?)", l)
    lt = re.search(rf"(?P<op><=?|>=?)\s*(?P<a>\d+(?:\.\d+)?)\s*(?P<u>years?|yrs?|y|months?|mos?|days?|d|weeks?|wks?)", l)
    if not (m or lt):
        return None
    if age is None:
        return "unknown"  # type: ignore[return-value]
    unit = (m or lt).group("u")[0]
    scale = {"y": 1.0, "m": 1 / 12, "d": 1 / 365.25, "w": 1 / 52.18}[unit]
    if m:
        return float(m.group("a")) * scale <= age <= float(m.group("b")) * scale + (1 * scale if unit == "y" else 0)
    v = float(lt.group("a")) * scale
    op = lt.group("op")
    return {"<": age < v, "<=": age <= v, ">": age > v, ">=": age >= v}[op]


def parse_range(text: str, sex: str = "", age: Optional[float] = None) -> ParsedRange:
    """Parse printed reference text. *sex* is "M"/"F"/"" and *age* is in years."""
    raw = (text or "").strip()
    if not raw:
        return ParsedRange()
    t = _norm(raw)

    # --- demographic (sex / age) segments -------------------------------------------------
    demos = list(_DEMO_RX.finditer(t))
    if demos:
        segs = []
        for i, m in enumerate(demos):
            end = demos[i + 1].start() if i + 1 < len(demos) else len(t)
            segs.append((m.group("label"), t[m.end():end].strip(" ;,|")))
        usable = [(l, s) for l, s in segs if s]
        if usable:
            chosen = None
            note = ""
            by_age = [(l, s, _age_match(l, age)) for l, s in usable]
            if any(a is not None for _, _, a in by_age):
                matches = [(l, s) for l, s, a in by_age if a is True]
                if matches:
                    chosen, note = matches[0], f"Age-specific range selected ({matches[0][0].strip(' :')})."
                else:
                    pr = parse_range(usable[0][1])
                    pr.text, pr.ambiguous, pr.kind = raw, True, "segments"
                    pr.note = "Age-specific ranges printed; patient age unknown so none selected."
                    pr.low = pr.high = None
                    return pr
            else:
                key = (sex or "").upper()
                for l, s in usable:
                    ll = l.lower().strip(" ():-")
                    is_f = ll.startswith("fe") or ll in ("f", "women") or "female" in ll
                    is_m = (not is_f) and (ll in ("m", "men") or "male" in ll)
                    if key == "F" and is_f or key == "M" and is_m:
                        chosen, note = (l, s), f"Range for {'female' if key == 'F' else 'male'} selected from the printed sex-specific ranges."
                        break
                if chosen is None:
                    has_sex_labels = any(re.search(r"male|female|men|women|^\(?[mf]\)?$", l.strip(" ():-"), re.I) for l, _ in usable)
                    if has_sex_labels and len(usable) >= 2:
                        pr = parse_range(usable[0][1])
                        pr.text, pr.ambiguous, pr.kind = raw, True, "segments"
                        pr.low = pr.high = None
                        pr.note = "Sex-specific ranges printed; patient sex unknown so none selected."
                        return pr
                    chosen = usable[0]
            if chosen is not None:
                pr = parse_range(chosen[1], sex, age)
                pr.text, pr.note = raw, note or pr.note
                if pr.kind == "none":
                    pr.kind = "segments"
                return pr

    # --- tiers ------------------------------------------------------------------------------
    tiers_m = list(_TIER_RX.finditer(t))
    if len(tiers_m) >= 2:
        tiers: list[dict[str, Any]] = []
        for i, m in enumerate(tiers_m):
            end = tiers_m[i + 1].start() if i + 1 < len(tiers_m) else len(t)
            sub = _single(t[m.end():end])
            tiers.append({"label": m.group("label").strip(), "low": sub.low, "high": sub.high,
                          "low_inc": sub.low_inc, "high_inc": sub.high_inc,
                          "text": t[m.end():end].strip(" ;,|")})
        primary = next((x for x in tiers if x["label"].lower().replace("  ", " ") in _PRIMARY_TIERS and (x["low"] is not None or x["high"] is not None)), None)
        if primary is None:
            # "Normal"-less lists e.g. "Low: <10, High: >100": nothing safe to pick
            primary = {"low": None, "high": None, "low_inc": True, "high_inc": True, "label": ""}
        return ParsedRange(low=primary["low"], high=primary["high"], low_inc=primary["low_inc"], high_inc=primary["high_inc"],
                           text=raw, kind="tiers", tiers=tiers,
                           note=(f"Multi-tier range; '{primary['label']}' tier used as the reference range." if primary["label"] else "Multi-tier range printed; no 'normal'/'desirable' tier found."))

    pr = _single(raw)
    pr.text = raw
    return pr


def flag_for(value: Optional[float], operator: str, low: Optional[float], high: Optional[float],
             low_inc: bool = True, high_inc: bool = True) -> str:
    """'H' above range, 'L' below range, 'N' within, '' when it cannot be decided."""
    if value is None or (low is None and high is None):
        return ""
    v = value
    if operator in ("<", "<="):
        # true value is below v
        if low is not None and v <= low:
            return "L"
        if high is not None and (v <= high):
            return "N" if low is None else ""
        return ""
    if operator in (">", ">="):
        if high is not None and v >= high:
            return "H"
        if low is not None and v >= low:
            return "N" if high is None else ""
        return ""
    if high is not None and (v > high or (v == high and not high_inc)):
        return "H"
    if low is not None and (v < low or (v == low and not low_inc)):
        return "L"
    return "N"


def deviation(value: Optional[float], low: Optional[float], high: Optional[float],
              low_inc: bool = True, high_inc: bool = True) -> tuple[str, Optional[float]]:
    """(direction, pct beyond the nearest limit). direction: 'above' | 'below' | ''."""
    f = flag_for(value, "", low, high, low_inc, high_inc)
    if f == "H" and high is not None and value is not None:
        return "above", (abs(value - high) / abs(high) * 100.0) if high else None
    if f == "L" and low is not None and value is not None:
        return "below", (abs(low - value) / abs(low) * 100.0) if low else None
    return "", None


def format_range(low: Optional[float], high: Optional[float], low_inc: bool = True, high_inc: bool = True) -> str:
    def f(x: float) -> str:
        return f"{x:g}"
    if low is not None and high is not None:
        return f"{f(low)} - {f(high)}"
    if high is not None:
        return f"{'<=' if high_inc else '<'} {f(high)}"
    if low is not None:
        return f"{'>=' if low_inc else '>'} {f(low)}"
    return ""
