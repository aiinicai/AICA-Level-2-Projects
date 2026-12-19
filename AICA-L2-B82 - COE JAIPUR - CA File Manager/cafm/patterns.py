"""Identifier extraction (PAN/GSTIN/CIN/FY/AY), filename intelligence and version keys."""
from __future__ import annotations
import re, datetime
from .defaults import ID_PATTERNS, VERSION_TOKENS

PAN_RE = re.compile(ID_PATTERNS["pan"])
GSTIN_RE = re.compile(ID_PATTERNS["gstin"])
CIN_RE = re.compile(ID_PATTERNS["cin"])
PAN_HOLDER = set("ABCFGHLJPT")  # valid 4th character

_FY_LABEL = re.compile(r"(?:\bF\.?\s?Y\.?|financial\s+year|previous\s+year)\s*[:\-–]?\s*(20\d{2})\s*[-–/_]\s*(\d{2}(?:\d{2})?)", re.I)
_AY_LABEL = re.compile(r"(?:\bA\.?\s?Y\.?|assessment\s+year)\s*[:\-–]?\s*(20\d{2})\s*[-–/_]\s*(\d{2}(?:\d{2})?)", re.I)
_BARE_FY = re.compile(r"(?<!\d)(20\d{2})\s*[-–_]\s*(\d{2}(?:\d{2})?)(?!\d)")
_AY_COMPACT = re.compile(r"\bA\.?Y\.?\s?(\d{2})(\d{2})\b", re.I)
_FY_COMPACT = re.compile(r"\bF\.?Y\.?\s?(\d{2})(\d{2})\b", re.I)

_GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _norm_fy(a: str, b: str) -> str | None:
    y1 = int(a)
    y2 = int(b) % 100
    if (y1 + 1) % 100 != y2:
        return None
    return f"{y1}-{y2:02d}"


def fy_to_ay(fy: str) -> str:
    y = int(fy[:4]) + 1
    return f"{y}-{(y + 1) % 100:02d}"


def ay_to_fy(ay: str) -> str:
    y = int(ay[:4]) - 1
    return f"{y}-{(y + 1) % 100:02d}"


def find_fy_ay(text: str, filename: bool = False) -> tuple[str | None, str | None, str]:
    """Return (fy, ay, source). Explicit labels beat bare year ranges."""
    for rx in (_AY_LABEL,):
        m = rx.search(text)
        if m:
            ay = _norm_fy(m.group(1), m.group(2))
            if ay:
                return ay_to_fy(ay), ay, "AY label"
    m = _FY_LABEL.search(text)
    if m:
        fy = _norm_fy(m.group(1), m.group(2))
        if fy:
            return fy, fy_to_ay(fy), "FY label"
    if filename:
        m = _AY_COMPACT.search(text)
        if m:
            ay = _norm_fy("20" + m.group(1), m.group(2))
            if ay:
                return ay_to_fy(ay), ay, "AY compact"
        m = _FY_COMPACT.search(text)
        if m:
            fy = _norm_fy("20" + m.group(1), m.group(2))
            if fy:
                return fy, fy_to_ay(fy), "FY compact"
        m = _BARE_FY.search(text)
        if m:
            fy = _norm_fy(m.group(1), m.group(2))
            if fy:
                return fy, fy_to_ay(fy), "bare range"
    return None, None, ""


def gstin_checksum_ok(g: str) -> bool:
    try:
        total = 0
        for i, ch in enumerate(g[:14]):
            v = _GST_CHARS.index(ch) * (1 if i % 2 == 0 else 2)
            total += v // 36 + v % 36
        return _GST_CHARS[(36 - total % 36) % 36] == g[14]
    except ValueError:
        return False


def find_ids(text: str) -> dict:
    """Extract validated PAN / GSTIN / CIN lists (order of first appearance, unique)."""
    t = text.upper()
    gst = []
    for g in GSTIN_RE.findall(t):
        st = int(g[:2])
        if 1 <= st <= 99 and g not in gst:
            gst.append(g)
    pans = []
    for p in PAN_RE.findall(t):
        if p[3] in PAN_HOLDER and p not in pans:
            pans.append(p)
    # a PAN embedded in a GSTIN is also valid evidence
    for g in gst:
        p = g[2:12]
        if p[3] in PAN_HOLDER and p not in pans:
            pans.append(p)
    cins = []
    for c in CIN_RE.findall(t):
        if c not in cins:
            cins.append(c)
    return {"pan": pans, "gstin": gst, "cin": cins}


_DATE_PATS = [
    (re.compile(r"(?<!\d)(\d{2})[-_.](\d{2})[-_.](20\d{2})(?!\d)"), "dmy"),
    (re.compile(r"(?<!\d)(20\d{2})[-_.]?(\d{2})[-_.]?(\d{2})(?!\d)"), "ymd"),
]


def find_date(text: str) -> datetime.date | None:
    for rx, order in _DATE_PATS:
        for m in rx.finditer(text):
            a, b, c = (int(x) for x in m.groups())
            try:
                d = datetime.date(c, b, a) if order == "dmy" else datetime.date(a, b, c)
            except ValueError:
                continue
            if 2000 <= d.year <= 2100:
                return d
    return None


_VER_TOK = re.compile(r"(?i)^(?:final|new|latest|copy|revised|rev\d*|updated|v\d+|version\d*|old|backup|bkp|draft|edited|\d+)$")


def name_key(filename: str) -> str:
    """Normalised stem so Final / Final2 / Final_new / Final_latest / 'Final (1)' share a key.
    Trailing version-ish tokens are dropped; the first token is always kept."""
    stem = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", filename).lower()
    stem = re.sub(r"\(\d+\)", " ", stem)
    toks = [t for t in re.split(r"[^a-z0-9]+", stem) if t]
    while len(toks) > 1 and _VER_TOK.match(toks[-1]):
        toks.pop()
    if toks:
        toks[-1] = re.sub(r"\d+$", "", toks[-1]) or toks[-1]
    return "".join(toks)


def version_hint(filename: str) -> str:
    stem = filename.rsplit(".", 1)[0].lower()
    hits = re.findall(r"final\d*|latest|new|revised|rev\d*|v\d+|copy|\(\d+\)|updated", stem)
    return ",".join(hits)


def skeleton(filename: str) -> str:
    """Filename skeleton used for learned rules: digits collapsed to '#'."""
    stem, _, ext = filename.lower().rpartition(".")
    if not stem:
        stem, ext = filename.lower(), ""
    stem = re.sub(r"\d+", "#", stem)
    stem = re.sub(r"[\s_\-]+", " ", stem).strip()
    return f"{stem}.{ext}"


def norm_name(s: str) -> str:
    s = s.lower().replace("&", " and ")
    s = re.sub(r"\bm/s\.?\b", " ", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


_SUFFIX = re.compile(r"\b(private limited|pvt ltd|pvt limited|p ltd|limited|ltd|llp|and co|co|company)\b", re.I)


def name_variants(name: str) -> set[str]:
    n = norm_name(name)
    out = {n}
    stripped = re.sub(r"\s+", " ", _SUFFIX.sub(" ", n)).strip()
    if stripped:
        out.add(stripped)
    return {v for v in out if v}
