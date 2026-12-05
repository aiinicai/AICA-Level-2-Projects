"""Identifier validation and name normalisation."""
from __future__ import annotations

import re

GSTIN_RE = re.compile(r"(?<![A-Z0-9])\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z](?![A-Z0-9])")
PAN_RE = re.compile(r"(?<![A-Z0-9])[A-Z]{5}\d{4}[A-Z](?![A-Z0-9])")
TAN_RE = re.compile(r"(?<![A-Z0-9])[A-Z]{4}\d{5}[A-Z](?![A-Z0-9])")
_ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_checksum_ok(gstin: str) -> bool:
    gstin = gstin.upper()
    if len(gstin) != 15 or any(c not in _ALNUM for c in gstin):
        return False
    total = 0
    for i, ch in enumerate(gstin[:14]):
        v = _ALNUM.index(ch) * (1 if i % 2 == 0 else 2)
        total += v // 36 + v % 36
    return _ALNUM[(36 - total % 36) % 36] == gstin[14]


# OCR look-alikes: what a character in a digit / letter position may really be
_AS_DIGIT = {"O": "0", "D": "0", "Q": "0", "U": "0", "I": "1", "L": "1", "J": "1", "T": "71", "Z": "2", "S": "58",
             "B": "8356", "G": "6", "A": "4", "E": "8", "Y": "7"}
_AS_LETTER = {"0": "OQD", "1": "IL", "2": "Z", "5": "S", "8": "B", "6": "G", "4": "A", "7": "T", "3": "B"}
# GSTIN layout: 2 digits, 5 letters, 4 digits, letter, entity (1-9/A-Z), 'Z', check character
_GST_SHAPE = "DDLLLLLDDDDLEZC"


def repair_gstin(token: str) -> str | None:
    """Fix OCR misreads in a GSTIN-like token using the GSTIN layout and its check character.
    Returns the corrected GSTIN only when exactly one candidate passes the checksum, else None."""
    t = re.sub(r"[^A-Z0-9]", "", token.upper())
    if not 14 <= len(t) <= 17:
        return None
    bases = [t] if len(t) == 15 else ([t[:i] + t[i + 1:] for i in range(len(t))] if len(t) == 16 else [])
    found: set[str] = set()
    for b in bases:
        if len(b) != 15:
            continue
        options = []
        for ch, kind in zip(b, _GST_SHAPE):
            if kind == "D":
                opts = ch if ch.isdigit() else _AS_DIGIT.get(ch, "")
            elif kind == "L":
                opts = ch if ch.isalpha() else _AS_LETTER.get(ch, "")
            elif kind == "Z":
                opts = "Z" if ch in "Z2" else ""
            elif kind == "E":
                opts = ch if ch != "0" else "D"
            else:
                opts = ch + (_AS_DIGIT.get(ch, "") if ch.isalpha() else _AS_LETTER.get(ch, ""))
            if not opts:
                break
            options.append(opts)
        else:
            combos = 1
            for o in options:
                combos *= len(o)
            if combos > 4096:
                continue
            stack = [""]
            for o in options:
                stack = [s + c for s in stack for c in o]
            for cand in stack:
                state = int(cand[:2])
                if (1 <= state <= 38 or state in (97, 99)) and GSTIN_RE.fullmatch(cand) and gstin_checksum_ok(cand):
                    found.add(cand)
    return found.pop() if len(found) == 1 else None


def repair_ocr_identifiers(text: str) -> str:
    """Replace GSTIN-like tokens in OCR text with their checksum-verified correction (originals kept otherwise)."""
    def fix(m):
        tok = m.group(0)
        if GSTIN_RE.fullmatch(tok.upper()) and gstin_checksum_ok(tok.upper()):
            return tok
        r = repair_gstin(tok)
        return r if r else tok
    return re.sub(r"(?<![A-Za-z0-9])[0-9OIZSDQ][0-9A-Za-z]{13,16}(?![A-Za-z0-9])", fix, text)


def pan_from_gstin(gstin: str) -> str:
    return gstin[2:12].upper() if len(gstin) == 15 else ""


def is_gstin(s: str) -> bool:
    return bool(GSTIN_RE.fullmatch(s.upper().strip()))


def is_pan(s: str) -> bool:
    return bool(PAN_RE.fullmatch(s.upper().strip()))


def is_tan(s: str) -> bool:
    return bool(TAN_RE.fullmatch(s.upper().strip()))


def find_gstins(text: str) -> list[tuple[str, int]]:
    up = text.upper()
    return [(m.group(0), m.start()) for m in GSTIN_RE.finditer(up)]


def find_pans(text: str) -> list[tuple[str, int]]:
    up = text.upper()
    return [(m.group(0), m.start()) for m in PAN_RE.finditer(up)]


def find_tans(text: str) -> list[tuple[str, int]]:
    up = text.upper()
    return [(m.group(0), m.start()) for m in TAN_RE.finditer(up)]


_NAME_SYN = {"PVT": "PRIVATE", "LTD": "LIMITED", "CO": "COMPANY", "ENT": "ENTERPRISE", "ENTERPRISES": "ENTERPRISE", "AND": "", "MS": "", "MESSRS": ""}


def canonical_name(name: str) -> str:
    """Uppercase, strip punctuation and honorific prefixes, unify Pvt/Private, Ltd/Limited."""
    s = re.sub(r"\bM\s*/\s*S\.?\b", " ", name or "", flags=re.I)
    s = s.upper().replace("&", " AND ")
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    words = [_NAME_SYN.get(w, w) for w in s.split()]
    return " ".join(w for w in words if w)


def core_name(name: str) -> str:
    """Canonical name without legal-form words, used only for fuzzy comparison."""
    drop = {"PRIVATE", "LIMITED", "LLP", "COMPANY", "OPC", "INDIA", "THE"}
    return " ".join(w for w in canonical_name(name).split() if w not in drop)


def digits_only(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def mask_account(acct: str) -> str:
    d = digits_only(acct)
    return ("X" * max(0, len(d) - 4)) + d[-4:] if d else ""


def last4(acct: str) -> str:
    d = digits_only(acct)
    return d[-4:] if len(d) >= 4 else ""
