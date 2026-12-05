"""
Generic, deterministic helpers that look for a form value inside the text of a
supporting document (text layer or OCR). Used by every form checker.
"""
from __future__ import annotations

import re
from datetime import date

from .normalise import all_amounts, norm_name, parse_date, similarity, words_to_amount

AMOUNT_CONTEXT = re.compile(
    r"(?i)(limit|sanction|facility|loan|amount|secured|aggregate|sum of|not exceeding|rupees|rs\.?|inr|₹)")


def _compact(s: str) -> str:
    s = (s or "").upper().replace("&", "AND")
    return re.sub(r"[^A-Z0-9]", "", s)


_SUFFIX_RX = re.compile(r"(PRIVATELIMITED|PVTLTD|PRIVATELTD|PVTLIMITED|LIMITED|LTD|LLP)$")


def compact_match(name: str, text: str) -> str:
    """Find `name` in `text` ignoring spaces, punctuation and the legal suffix; also tolerates a
    bracketed place name written short, e.g. 'SARATCHATTERJEE&CO(VSP)PVTLTD'."""
    core = re.sub(r"\(.*?\)", " ", name or "")
    core = _SUFFIX_RX.sub("", _compact(core))
    if len(core) < 6:
        return ""
    for ln in (text or "").split("\n"):
        c = _compact(ln)
        i = c.find(core)
        if i >= 0:
            return ln.strip()[:80]
    return ""


def best_name_match(name: str, text: str) -> tuple[float, str]:
    """Best fuzzy match of `name` against windows of each line of `text`."""
    target = norm_name(name)
    if not target or not text:
        return 0.0, ""
    hit = compact_match(name, text)
    if hit:
        return 96.0, hit
    k = len(target.split())
    best = (0.0, "")
    lines = text.split("\n")
    # also try joining consecutive lines (names often wrap)
    lines += [lines[i] + " " + lines[i + 1] for i in range(len(lines) - 1)]
    for ln in lines:
        words = ln.split()
        for size in (k - 1, k, k + 1, k + 2):
            if size < 1:
                continue
            for j in range(0, max(1, len(words) - size + 1)):
                chunk = " ".join(words[j:j + size])
                sc = similarity(chunk, name)
                if sc > best[0]:
                    best = (sc, chunk)
    return best


def amounts_in_context(text: str, min_value: float = 10000) -> list[float]:
    """Amounts that sit next to words like limit / sanctioned / loan, plus amounts in words."""
    out = []
    money = re.compile(r"(?i)(?:rs\.?|inr|₹)\s*[0-9][0-9,]*(?:\.\d+)?(?:\s*(?:crores?|cr|lakhs?|lacs?|million|mn))?"
                       r"|[0-9]{1,3}(?:,[0-9]{2,3})+(?:\.\d+)?|[0-9]+(?:\.\d+)?\s*(?:crores?|cr|lakhs?|lacs?|million|mn)\b")
    for ln in (text or "").split("\n"):
        if AMOUNT_CONTEXT.search(ln):
            for m in money.finditer(ln):          # needs Rs/₹, Indian commas or a unit: skips PIN codes
                out += all_amounts(m.group(0), min_value)
            m = re.search(r"(?i)rupees\s+([a-z\s-]+?)(?:only|\)|$)", ln)
            if m:
                w = words_to_amount(m.group(1))
                if w and w >= min_value:
                    out.append(w)
    return _drop_ocr_twins(out)


def _round_score(v: float) -> int:
    s = str(int(round(v)))
    return len(s) - len(s.rstrip("0"))


def _drop_ocr_twins(values: list[float]) -> list[float]:
    """OCR noise can turn 3,00,00,000/- into 3,00,00,006. When two amounts differ by a
    few rupees only, keep the rounder one."""
    keep: list[float] = []
    for v in sorted(set(values), key=lambda x: (-_round_score(x), -x)):
        if not any(abs(v - k) <= 10 for k in keep):
            keep.append(v)
    return sorted(keep, reverse=True)


def amount_present(value: float, text: str) -> bool:
    return any(abs(a - value) < 1 for a in amounts_in_context(text, 1)) or \
        any(abs(a - value) < 1 for a in all_amounts(text, 1))


def dates_in(text: str) -> list[date]:
    found = []
    pats = [r"\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{4}\b",
            r"\b\d{1,2}(?:st|nd|rd|th)?[\s.]+(?:day[\s.,]+of[\s.]+)?[A-Za-z]{3,9}[,.]?\s+\d{4}\b",
            r"\b[A-Za-z]{3,9}\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}\b"]
    for p in pats:
        for m in re.finditer(p, text or ""):
            d = parse_date(m.group(0))
            if d:
                found.append(d)
    return sorted(set(found))


def rates_in(text: str) -> list[float]:
    """Percentages that appear near 'interest' / 'ROI' / 'rate' (excluding margins)."""
    out = []
    for ln in (text or "").split("\n"):
        if re.search(r"(?i)interest|\broi\b|rate", ln) and not re.search(r"(?i)margin|guarantee cover|credit guarantee", ln):
            # skip spreads such as "Repo + 3.00%" / "MCLR + 1.00% Spread"
            out += [float(x) for x in re.findall(r"(?<![+]\s)(?<![+])(\d{1,2}(?:\.\d{1,2})?)\s*%(?!\s*spread)", ln, re.I)]
    return sorted(set(r for r in out if 0 < r < 40))


def tenors_in_months(text: str) -> list[int]:
    out = []
    for ln in (text or "").split("\n"):
        if re.search(r"(?i)tenor|tenure|repay|period|term", ln):
            for n, unit in re.findall(r"(\d{1,3})\s*(months?|years?|yrs?)", ln, re.I):
                out.append(int(n) * (12 if unit.lower().startswith("y") else 1))
    return sorted(set(out))


CIN_RX = re.compile(r"^([LU])(\d{5})([A-Z]{2})(\d{4})([A-Z]{3})(\d{6})$")
STATE_CODES = {
    "WB": "West Bengal", "MH": "Maharashtra", "DL": "Delhi", "KA": "Karnataka", "TN": "Tamil Nadu",
    "TG": "Telangana", "TS": "Telangana", "AP": "Andhra Pradesh", "GJ": "Gujarat", "RJ": "Rajasthan",
    "UP": "Uttar Pradesh", "KL": "Kerala", "OR": "Odisha", "OD": "Odisha", "HR": "Haryana",
    "PB": "Punjab", "MP": "Madhya Pradesh", "BR": "Bihar", "JH": "Jharkhand", "AS": "Assam",
    "CH": "Chandigarh", "GA": "Goa", "CT": "Chhattisgarh", "UR": "Uttarakhand", "UT": "Uttarakhand",
    "HP": "Himachal Pradesh", "JK": "Jammu and Kashmir", "PY": "Puducherry",
}
CIN_TYPES = {"PTC": "Private company", "PLC": "Public company", "OPC": "One Person Company",
             "NPL": "Section 8 company", "GOI": "Government company (Union)", "SGC": "State Government company",
             "FTC": "Subsidiary of foreign company", "GAP": "Guarantee & association public",
             "GAT": "Guarantee & association private", "ULL": "Unlimited liability public",
             "ULT": "Unlimited liability private", "FLC": "Financial lease company"}


def decode_cin(cin: str) -> dict | None:
    m = CIN_RX.match((cin or "").strip().upper())
    if not m:
        return None
    listed, nic, st, yr, typ, regno = m.groups()
    return {"listed": listed == "L", "nic": nic, "state_code": st, "state": STATE_CODES.get(st, st),
            "year": int(yr), "type_code": typ, "type": CIN_TYPES.get(typ, typ), "reg_no": regno}
