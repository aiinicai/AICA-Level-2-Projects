"""Layout reconstruction: words -> lines -> cells -> table rows, with section headers.

Works the same for pdfplumber words (text pages) and OCR word boxes (scans). Layout
adapters carry the few differences between common Indian lab report styles; a generic
adapter is the fallback.
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from typing import Optional

from .models import BBox, Word
from .parameters import get_db
from .ranges import NUM, parse_number
from .units import is_known_unit

# ---------------------------------------------------------------------------------------------
# Lines and cells
# ---------------------------------------------------------------------------------------------


@dataclass
class Cell:
    words: list[Word]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def x0(self) -> float:
        return min(w.x0 for w in self.words)

    @property
    def x1(self) -> float:
        return max(w.x1 for w in self.words)


@dataclass
class Line:
    page: int
    cells: list[Cell]
    top: float
    bottom: float

    @property
    def words(self) -> list[Word]:
        return [w for c in self.cells for w in c.words]

    @property
    def text(self) -> str:
        return " ".join(c.text for c in self.cells)

    @property
    def gapped(self) -> str:
        return "   ".join(c.text for c in self.cells)

    @property
    def x0(self) -> float:
        return self.cells[0].x0

    @property
    def x1(self) -> float:
        return self.cells[-1].x1

    @property
    def height(self) -> float:
        return max(self.bottom - self.top, 1.0)


def build_lines(words: list[Word], page: int, gap_factor: float = 1.0) -> list[Line]:
    """Group words into lines by y position and then into cells by horizontal gaps."""
    if not words:
        return []
    ws = sorted(words, key=lambda w: (w.yc, w.x0))
    groups: list[list[Word]] = []
    cur: list[Word] = []
    cur_top = cur_bot = 0.0
    for w in ws:
        if not cur:
            cur, cur_top, cur_bot = [w], w.top, w.bottom
            continue
        overlap = min(cur_bot, w.bottom) - max(cur_top, w.top)
        if overlap >= 0.5 * min(cur_bot - cur_top, w.height):
            cur.append(w)
            cur_top, cur_bot = min(cur_top, w.top), max(cur_bot, w.bottom)
        else:
            groups.append(cur)
            cur, cur_top, cur_bot = [w], w.top, w.bottom
    if cur:
        groups.append(cur)
    lines: list[Line] = []
    for g in groups:
        g.sort(key=lambda w: w.x0)
        h = statistics.median([w.height for w in g]) if g else 8.0
        thr = max(gap_factor * h, 4.0)
        cells: list[list[Word]] = [[g[0]]]
        for w in g[1:]:
            if w.x0 - cells[-1][-1].x1 > thr:
                cells.append([w])
            else:
                cells[-1].append(w)
        lines.append(Line(page, [Cell(c) for c in cells], min(w.top for w in g), max(w.bottom for w in g)))
    return lines


# ---------------------------------------------------------------------------------------------
# Token classification
# ---------------------------------------------------------------------------------------------

_FLAGS = {
    "h": "H", "hh": "H", "high": "H", "↑": "H", "(h)": "H", "[h]": "H", "h*": "H", "^": "H", "hi": "H", "▲": "H",
    "l": "L", "ll": "L", "low": "L", "↓": "L", "(l)": "L", "[l]": "L", "l*": "L", "lo": "L", "▼": "L",
    "c": "C", "crit": "C", "critical": "C", "panic": "C", "**": "C", "(c)": "C", "hh*": "C", "ll*": "C",
    "*": "A", "a": "A", "abn": "A", "abnormal": "A", "(a)": "A",
}
_CRITICAL_RAW = {"hh", "ll", "crit", "critical", "panic", "**", "c", "(c)", "hh*", "ll*"}

_QUAL_WORDS = {
    "negative", "positive", "non", "reactive", "nonreactive", "non-reactive", "absent", "present", "nil", "trace", "normal",
    "abnormal", "clear", "turbid", "hazy", "cloudy", "yellow", "pale", "straw", "amber", "dark", "red", "brown", "colourless",
    "colorless", "detected", "not", "seen", "few", "occasional", "plenty", "moderate", "many", "rare", "adequate", "scanty",
    "found", "noted", "observed", "borderline", "weakly", "strongly", "equivocal", "indeterminate", "reaction", "acidic",
    "alkaline", "neutral", "slightly", "mild", "marked", "growth", "no", "sterile", "growth.", "(-)", "(+)", "-", "+",
    "a", "b", "ab", "o", "rh", "d", "lemon", "orange", "greenish", "cream", "white", "pink", "smoky", "slight", "loose",
    "formed", "semi", "soft", "hard", "watery", "mucoid", "pasty", "bloody", "tr", "n", "neg", "pos", "ve", "+ve", "-ve",
    "insufficient", "inadequate", "sample", "quantity", "nos", "per", "hpf", "0", "reactive.", "non-reactive.", "e.coli",
}
_QUAL_RX = re.compile(r"^(?:\d\+|\++|\(?[+-]\)?|\d\+\+?)$")
_QUAL_STOP_AFTER = {"hpf", "/hpf"}

_RANGE_START_RX = re.compile(
    r"(?:(?<!\S)(?:<=?|>=?|≤|≥)\s*\d)"
    r"|(?:(?<!\S)\d[\d.,]*\s*(?:-|–|—|to)\s*\d)"
    r"|(?:(?<!\S)(?:up\s*to|upto|less\s+than|greater\s+than|more\s+than|not\s+more\s+than|not\s+less\s+than|max|min|below|above)\b)"
    r"|(?:(?<!\S)(?:desirable|optimal|near\s+optimal|borderline|normal|male|female|males|females|adult|adults|child|children|infant|"
    r"\(m\)|\(f\)|m\s*:|f\s*:|men|women|low\s*:|high\s*:|very\s+high|non[\s-]*diabetic|pre[\s-]*diabetic|diabetic|deficient|insufficient|"
    r"sufficient|negative\s*:)(?=[\s:(]|$))",
    re.I,
)

_VALUE_RX = re.compile(rf"^(?P<op>[<>]=?|≤|≥)?\s*(?P<num>{NUM})(?P<flag>\*{{1,2}}|[HL]|\([HL]\)|[↑↓])?$")
_GLUED_UNIT_RX = re.compile(rf"^(?P<num>{NUM})(?P<unit>[A-Za-zµμ%/].*)$")
_RANGE_VALUE_RX = re.compile(rf"^(?:{NUM})\s*(?:-|–|to)\s*(?:{NUM})$")

_CONFUSABLE = {"O": "0", "o": "0", "D": "0", "l": "1", "I": "1", "|": "1", "S": "5", "s": "5", "B": "8", "Z": "2"}

TABLE_HEADER_WORDS = {
    "test", "tests", "investigation", "investigations", "parameter", "parameters", "result", "results", "value", "observed",
    "unit", "units", "reference", "range", "normal", "biological", "interval", "method", "flag", "remarks", "bio", "ref",
    "description", "name", "analyte", "intervals", "values", "status", "specimen",
}
_SKIP_LINE_RX = re.compile(
    r"^(?:page\s*\d|\*{2,}|-{3,}|={3,}|end\s+of|note\b|notes\b|method\b|interpretation|comment|remark|clinical|kindly|please|printed|"
    r"checked|verified|authori[sz]ed|dr\.?\s|tel\b|phone|ph\b|email|e-mail|www\.|website|address|lab\s*no|sample\s*(?:id|no)|barcode|"
    r"reg(?:istration)?\s*(?:no|id|date)|patient|age\b|sex\b|gender|name\b|date\b|ref(?:erred)?\.?\s*by|collected|received|reported|"
    r"report\s*(?:date|status)|uhid|mrn|pid\b|visit|bill|invoice|order|accession|sample\s*type|specimen|home\s*collection|"
    r"this\s+report|results?\s+relate|disclaimer|scan\s+qr|nabl|iso\s|cap\b|thank|pathologist|consultant|md\b|m\.d|dnb|"
    r"technician|signature|laboratory\s+(?:director|incharge)|generated|doctor|referral|lab\s+name|\d+\s*/\s*\d+\s*$)",
    re.I,
)
_NOTE_START_RX = re.compile(r"^(?:note|notes|method|interpretation|comment|comments|remark|remarks|clinical|kindly|please|reference|\*|#|\()", re.I)

_TIER_LINE_RX = re.compile(
    r"^(?:desirable|optimal|near[\s/-]*optimal|above\s+optimal|borderline(?:\s+high)?|very\s+high|high|low|normal|sufficient|insufficient|"
    r"deficient|toxic|intermediate|non[\s-]*diabetic|pre[\s-]*diabetic|diabetic|male|female|males|females|adult\s*(?:male|female)?|"
    r"children|child|infants?|newborns?|men|women|\(m\)|\(f\)|m|f|high\s+risk|low\s+risk|average\s+risk|increased\s+risk|"
    r"(?:\d+(?:\.\d+)?\s*(?:-|to)\s*\d+(?:\.\d+)?|[<>]=?\s*\d+(?:\.\d+)?)\s*(?:years?|yrs?|y|months?|days?))\b\s*[:\-]?\s*(?:[<>=≤≥]|up\s*to|upto|less|more|greater|\d|\()",
    re.I,
)


def norm_flag(tok: str) -> Optional[str]:
    return _FLAGS.get(tok.strip().lower())


def is_value_token(tok: str) -> bool:
    return bool(_VALUE_RX.match(tok.strip()))


def repair_numeric(tok: str) -> Optional[str]:
    """OCR character-confusion repair, applied ONLY to tokens that are mostly digits."""
    t = tok.strip()
    m = re.match(r"^([<>]=?)?(.+)$", t)
    if not m:
        return None
    op, body = m.group(1) or "", m.group(2)
    if not body or len(body) > 8:
        return None
    digits = sum(c.isdigit() for c in body)
    conf = sum(c in _CONFUSABLE for c in body)
    others = [c for c in body if not (c.isdigit() or c in _CONFUSABLE or c in ".,")]
    if others or digits < 1 or conf == 0 or digits < conf:
        return None
    fixed = "".join(_CONFUSABLE.get(c, c) for c in body)
    return op + fixed if re.fullmatch(rf"{NUM}", fixed) else None


@dataclass
class RawRow:
    page: int
    panel: str
    raw_name: str
    value_text: str = ""
    value: Optional[float] = None
    operator: str = ""
    qualitative: Optional[str] = None
    unit_raw: str = ""
    ref_text: str = ""
    flag_printed: str = ""
    critical_printed: bool = False
    bbox: Optional[BBox] = None
    conf: float = 1.0
    repaired: bool = False
    notes: list[str] = field(default_factory=list)
    tail_lines: list[str] = field(default_factory=list)


@dataclass
class LayoutResult:
    adapter: str
    lines: list[Line]
    rows: list[RawRow]
    page_sizes: dict[int, tuple[float, float]]


# ---------------------------------------------------------------------------------------------
# Adapters
# ---------------------------------------------------------------------------------------------

@dataclass
class Adapter:
    name: str
    markers: tuple[str, ...] = ()
    gap_factor: float = 1.0
    skip_method_lines: bool = True

    def score(self, lines: list[Line]) -> float:
        text = " ".join(l.text.lower() for l in lines[:60])
        return float(sum(1 for m in self.markers if m in text))


ADAPTERS = [
    Adapter("tabular-result-unit-reference", ("test name", "result", "unit", "reference")),
    Adapter("investigation-observed-value", ("investigation", "observed value", "reference range", "units")),
    Adapter("description-method-tiered", ("test description", "reference value", "method")),
    Adapter("generic"),
]


def choose_adapter(lines: list[Line]) -> Adapter:
    best = max(ADAPTERS[:-1], key=lambda a: a.score(lines))
    return best if best.score(lines) >= 2 else ADAPTERS[-1]


# ---------------------------------------------------------------------------------------------
# Row parsing
# ---------------------------------------------------------------------------------------------

def _is_table_header(line: Line) -> bool:
    toks = [re.sub(r"[^a-z]", "", w.text.lower()) for w in line.words]
    hits = sum(1 for t in toks if t in TABLE_HEADER_WORDS)
    letters = [t for t in toks if t]
    if not letters:
        return False
    nums = sum(1 for w in line.words if re.search(r"\d", w.text))
    return hits >= 2 and nums == 0 and hits / len(letters) >= 0.5


def _header_skip_ranges(line: Line) -> list[tuple[float, float]]:
    out = []
    for c in line.cells:
        if re.search(r"method|remark|comment|note|specimen|sample", c.text, re.I) and not re.search(r"result|value|unit|range", c.text, re.I):
            out.append((c.x0 - 3, c.x1 + 3))
    return out


def _is_section_header(line: Line, page_w: float) -> bool:
    t = line.text.strip()
    if len(line.cells) != 1 or not t or len(t) > 60 or len(t.split()) > 8:
        return False
    if re.search(r"\d{3,}", t) or t.endswith(".") or t.endswith(","):
        return False
    if _NOTE_START_RX.match(t) or _SKIP_LINE_RX.match(t):
        return False
    letters = [c for c in t if c.isalpha()]
    if len(letters) < 4:
        return False
    upper_ratio = sum(c.isupper() for c in letters) / len(letters)
    if upper_ratio >= 0.7:
        return True
    return bool(get_db().match(t).canonical is None and (t.istitle() or t.endswith(":")) and len(t.split()) <= 5)


def _has_value_after_name(line: Line) -> bool:
    return any(is_value_token(w.text) for w in line.words[1:])


def _tokens_of(cells: list[Cell]) -> list[Word]:
    return [w for c in cells for w in c.words]


def _clean_name(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^[\d]+[.)]\s+", "", s)
    s = s.rstrip(":*").strip()
    return s


def _union_bbox(words: list[Word], page_w: float, page_h: float) -> BBox:
    x0 = min(w.x0 for w in words) / page_w
    x1 = max(w.x1 for w in words) / page_w
    y0 = min(w.top for w in words) / page_h
    y1 = max(w.bottom for w in words) / page_h
    pad = 0.004
    return (max(0.0, x0 - pad), max(0.0, y0 - pad), min(1.0, x1 + pad), min(1.0, y1 + pad))


def _split_trailing_unit(tokens: list[str]) -> tuple[list[str], str]:
    """Peel a known unit off the end of tokens (used when the unit follows the range)."""
    for n in (3, 2, 1):
        if len(tokens) > n:
            cand = " ".join(tokens[-n:])
            if is_known_unit(cand) and not re.fullmatch(rf"[<>=\d.\-–\s]+", cand):
                return tokens[:-n], cand
    return tokens, ""


def parse_row(line: Line, panel: str, page_w: float, page_h: float, skip_ranges: list[tuple[float, float]],
              allow_unknown: bool, extra_name_cells: int = 0) -> Optional[RawRow]:
    """Turn a table line into a RawRow, or None if it is not a parameter result row."""
    cells = [c for c in line.cells if not any(a <= (c.x0 + c.x1) / 2 <= b for a, b in skip_ranges)]
    if len(cells) < 1:
        return None
    words = _tokens_of(cells)
    if len(words) < 2:
        return None
    db = get_db()

    # name = first cell (plus leading cells that are clearly still name text)
    name_cells = [cells[0]]
    idx = 1
    while idx < len(cells) and extra_name_cells > 0:
        name_cells.append(cells[idx])
        idx += 1
        extra_name_cells -= 1
    rest_cells = cells[idx:]
    name_text = " ".join(c.text for c in name_cells)
    rest = _tokens_of(rest_cells)
    word_cell = {id(w): ci for ci, c in enumerate(rest_cells) for w in c.words}

    # OCR/pdf layouts where name and value share one cell (no wide gap): peel the trailing number off the name cell
    if not any(is_value_token(w.text) or _GLUED_UNIT_RX.match(w.text) for w in rest) and not any(
            _looks_qual(w.text) for w in rest):
        nw = name_cells[0].words
        for k in range(1, len(nw)):
            if is_value_token(nw[k].text) and re.search(r"[A-Za-z)]$", nw[k - 1].text):
                name_text = " ".join(w.text for w in nw[:k])
                rest = nw[k:] + rest
                break

    # --- find the value -------------------------------------------------------------------------
    qual_ok = True
    m_name = db.match(_clean_name(name_text), panel=panel)
    pdef = db.get(m_name.canonical)
    is_qual_param = bool(pdef and pdef.type == "qualitative")

    value_text = ""
    value: Optional[float] = None
    operator = ""
    qualitative: Optional[str] = None
    flag = ""
    crit = False
    used_words: list[Word] = list(name_cells[0].words) if name_cells else []
    conf_parts: list[float] = [w.conf for w in used_words]
    repaired = False
    notes: list[str] = []
    i = 0
    tail_start = 0
    n = len(rest)
    while i < n:
        t = rest[i].text.strip()
        if t in (":", "-", "–") and i + 1 < n:
            i += 1
            continue
        m = _VALUE_RX.match(t)
        if not m and t in ("<", ">", "<=", ">=", "≤", "≥") and i + 1 < n and _VALUE_RX.match(rest[i + 1].text.strip()):
            m2 = _VALUE_RX.match(rest[i + 1].text.strip())
            operator = t.replace("≤", "<=").replace("≥", ">=")
            value = parse_number(m2.group("num"))
            value_text = f"{operator}{m2.group('num')}"
            used_words += [rest[i], rest[i + 1]]
            if m2.group("flag"):
                flag = norm_flag(m2.group("flag")) or ""
            i += 2
            tail_start = i
            break
        if m:
            # a range-like value ("2-3 /hpf") is handled below; here a plain number
            nxt = rest[i + 1].text.strip() if i + 1 < n else ""
            nxt2 = rest[i + 2].text.strip() if i + 2 < n else ""
            if nxt in ("-", "–", "to") and _VALUE_RX.match(nxt2) and i + 3 <= n and _microscopy_range(rest, i):
                value_text = f"{t}-{nxt2}"
                qualitative = value_text
                used_words += rest[i:i + 3]
                i += 3
                tail_start = i
                break
            op = (m.group("op") or "").replace("≤", "<=").replace("≥", ">=")
            operator = op
            value = parse_number(m.group("num"))
            value_text = f"{op}{m.group('num')}"
            used_words.append(rest[i])
            if m.group("flag"):
                flag = norm_flag(m.group("flag")) or ""
                if m.group("flag") in ("**",):
                    crit = True
            i += 1
            tail_start = i
            break
        gm = _GLUED_UNIT_RX.match(t)
        if gm and is_known_unit(gm.group("unit")):
            value = parse_number(gm.group("num"))
            value_text = gm.group("num")
            used_words.append(rest[i])
            rest = rest[:i + 1] + [Word(gm.group("unit"), rest[i].x1, rest[i].x1, rest[i].top, rest[i].bottom, rest[i].conf, rest[i].page)] + rest[i + 1:]
            n = len(rest)
            i += 1
            tail_start = i
            break
        if _RANGE_VALUE_RX.match(t) and _microscopy_range(rest, i):
            value_text = t
            qualitative = t
            used_words.append(rest[i])
            i += 1
            tail_start = i
            break
        if _looks_qual(t) or (is_qual_param and re.search(r"[A-Za-z]", t)):
            # greedy qualitative phrase
            j = i
            phrase: list[str] = []
            cell0 = word_cell.get(id(rest[i]))
            while j < n:
                if word_cell.get(id(rest[j])) != cell0:
                    break                      # a result never spans two table cells
                tj = rest[j].text.strip()
                if _RANGE_START_RX.match(tj) and not _looks_qual(tj):
                    break
                if (is_qual_param and re.search(r"[A-Za-z/]", tj) and not is_known_unit(tj) and norm_flag(tj) is None) or _looks_qual(tj):
                    if tj.lower() in _QUAL_STOP_AFTER:
                        break
                    phrase.append(tj)
                    j += 1
                    if len(phrase) >= 5:
                        break
                else:
                    break
            if phrase:
                qualitative = " ".join(phrase).strip()
                value_text = qualitative
                used_words += rest[i:j]
                i = j
                tail_start = i
                break
        rep = repair_numeric(t)
        if rep is not None and i + 1 <= n:
            m3 = _VALUE_RX.match(rep)
            if m3:
                operator = (m3.group("op") or "")
                value = parse_number(m3.group("num"))
                value_text = f"{operator}{m3.group('num')}"
                repaired = True
                notes.append(f"OCR character repair applied to value ('{t}' read as '{value_text}').")
                used_words.append(rest[i])
                i += 1
                tail_start = i
                break
        # stray token between name and value: allow a short alphabetic method word only if value follows soon
        if i < 2 and re.search(r"[A-Za-z]", t) and not is_known_unit(t):
            if any(is_value_token(x.text) for x in rest[i + 1:i + 3]):
                i += 1
                continue
        return None
    if not value_text:
        return None

    tail_words = rest[tail_start:]
    tail_toks = [w.text for w in tail_words]
    # flags and unit/range
    kept: list[str] = []
    for tk in tail_toks:
        f = norm_flag(tk)
        if f and not kept_has_range(kept):
            flag = flag or f
            if tk.strip().lower() in _CRITICAL_RAW:
                crit = True
        else:
            kept.append(tk)
    tail = " ".join(kept)
    unit_text, ref_text = tail, ""
    m_rs = _RANGE_START_RX.search(tail)
    if m_rs:
        unit_text = tail[:m_rs.start()].strip()
        ref_text = tail[m_rs.start():].strip()
        if not unit_text and ref_text:
            # range first, unit after: "13.0 - 17.0 g/dL"
            parts, tu = _split_trailing_unit(ref_text.split())
            if tu:
                ref_text, unit_text = " ".join(parts), tu
    unit_text = unit_text.strip(" ()[]")
    if qualitative is not None and unit_text and not ref_text and not is_known_unit(unit_text) \
            and all(_looks_qual(t) or t.lower().strip(".,") in ("pale", "dark") for t in unit_text.split()):
        ref_text, unit_text = unit_text, ""          # "Negative   Negative": result then expected value
    if unit_text and len(unit_text.split()) > 3 and not is_known_unit(unit_text):
        notes.append("Unit text looked unreliable and was ignored.")
        unit_text = ""
    if unit_text and re.fullmatch(r"[\d.,\-–\s]+", unit_text):
        unit_text = ""

    name = _clean_name(name_text)
    if not name or not re.search(r"[A-Za-z]", name):
        return None
    if not allow_unknown:
        accept = m_name.canonical is not None or (unit_text and is_known_unit(unit_text)) and ref_text
        if not accept:
            return None
    # words that belong to the row for bbox / confidence
    row_words = [w for c in cells for w in c.words]
    conf_vals = [w.conf for w in used_words] + [w.conf for w in tail_words]
    row = RawRow(
        page=line.page, panel=panel, raw_name=name, value_text=value_text, value=value, operator=operator, qualitative=qualitative,
        unit_raw=unit_text, ref_text=ref_text, flag_printed=flag, critical_printed=crit,
        bbox=_union_bbox(row_words, page_w, page_h), conf=min(conf_vals) if conf_vals else 1.0,
        repaired=repaired, notes=notes,
    )
    # a mean is kinder than a min for long names; blend so one bad token still lowers the score
    if conf_vals:
        row.conf = 0.5 * min(conf_vals) + 0.5 * (sum(conf_vals) / len(conf_vals))
    return row


def kept_has_range(kept: list[str]) -> bool:
    return bool(_RANGE_START_RX.search(" ".join(kept)))


def _looks_qual(tok: str) -> bool:
    t = tok.strip().lower().strip(".,;")
    return bool(t in _QUAL_WORDS and not t in ("a", "b", "o", "d", "n", "-", "+", "no", "per", "0", "sample", "quantity", "nos", "tr", "ve")
                or _QUAL_RX.match(tok.strip()) and tok.strip() not in ("-", "–")
                or t in ("a", "b", "o", "ab"))


def _microscopy_range(rest: list[Word], i: int) -> bool:
    """'2-3' is a RESULT (pus cells) when a second range or a /hpf-style unit follows."""
    tail = " ".join(w.text for w in rest[i:])
    hits = len(re.findall(rf"(?<!\S)(?:{NUM})\s*(?:-|–|to)\s*(?:{NUM})", tail))
    return hits >= 2 or bool(re.search(r"/\s*hpf|/\s*lpf|hpf|cells\s*/", tail, re.I))


def parse_table(lines: list[Line], page_sizes: dict[int, tuple[float, float]], adapter: Adapter) -> list[RawRow]:
    """Walk lines in order, carrying section headers, joining multi-line names and tier lines."""
    rows: list[RawRow] = []
    panel = ""
    db = get_db()
    last_page = -1
    in_table = False
    skip_ranges: list[tuple[float, float]] = []
    pending: Optional[Line] = None
    prev_row: Optional[RawRow] = None
    for li, line in enumerate(lines):
        pw, ph = page_sizes.get(line.page, (595.0, 842.0))
        if line.page != last_page:
            in_table, last_page, pending, prev_row = False, line.page, None, None
            skip_ranges = []
        text = line.text.strip()
        if not text:
            continue
        if _is_table_header(line):
            in_table, pending = True, None
            skip_ranges = _header_skip_ranges(line)
            continue
        # a pending name-only line is resolved by the line that follows it
        if pending is not None:
            joined = _try_join(pending, line, pw, ph, panel, skip_ranges, in_table)
            if joined is not None:
                rows.append(joined)
                prev_row = joined
                pending = None
                in_table = True
                continue
            # not a continuation: the pending line was a header
            if _is_section_header(pending, pw) and in_table:
                panel = _clean_panel(pending.text)
            pending = None
        # tier / sex / age continuation of the previous row's range
        if prev_row is not None and _TIER_LINE_RX.match(text) and not _has_value_after_name_strict(line):
            prev_row.ref_text = (prev_row.ref_text + " " + text).strip()
            prev_row.tail_lines.append(text)
            continue
        if adapter.skip_method_lines and re.match(r"^(?:method|methodology)\s*[:\-]", text, re.I):
            continue
        allow_unknown = in_table
        row = parse_row(line, panel, pw, ph, skip_ranges, allow_unknown)
        if row is not None and _SKIP_LINE_RX.match(text) and not (db.match(row.raw_name, panel=panel).canonical):
            row = None
        if row is not None:
            if not in_table:
                in_table = True
            rows.append(row)
            prev_row = row
            continue
        if _SKIP_LINE_RX.match(text) or _NOTE_START_RX.match(text):
            continue
        if len(line.cells) == 1 and not re.search(r"\d", text[:3]):
            pending = line
            continue
        if _is_section_header(line, pw) and in_table:
            panel = _clean_panel(text)
    if pending is not None and in_table and _is_section_header(pending, 0):
        pass
    return rows


def _has_value_after_name_strict(line: Line) -> bool:
    """A real parameter row has its name first and then a value; tier lines start with a label."""
    return False


def _clean_panel(t: str) -> str:
    return re.sub(r"\s+", " ", t.strip().strip(":-– ")).strip()


def _try_join(pending: Line, line: Line, pw: float, ph: float, panel: str, skip_ranges: list[tuple[float, float]], in_table: bool) -> Optional[RawRow]:
    """Join a name-only line with the line below when that line carries the values."""
    gap = line.top - pending.bottom
    if gap > 2.2 * max(pending.height, line.height):
        return None
    db = get_db()
    first = line.cells[0]
    first_is_value = is_value_token(first.words[0].text) or _looks_qual(first.words[0].text) and len(line.cells) > 1 and not db.match(first.text).canonical
    # case (c): the values line has no name of its own
    if first_is_value and len(line.cells) >= 1:
        synthetic = Line(line.page, [Cell(list(pending.words))] + line.cells, pending.top, line.bottom)
        return parse_row(synthetic, panel, pw, ph, skip_ranges, True) if (in_table or db.match(pending.text, panel=panel).canonical) else None
    # case (b): a wrapped name ("Mean Corpuscular Haemoglobin" / "Concentration (MCHC)   33.1 ...")
    if not _has_value_after_name(line):
        return None
    pend_txt = pending.text.strip()
    cont_txt = first.text.strip()
    joined_name = f"{pend_txt} {cont_txt}"
    pend_upper = sum(c.isupper() for c in pend_txt if c.isalpha()) / max(1, sum(c.isalpha() for c in pend_txt)) >= 0.8
    cont_starts_lower = bool(re.match(r"^[a-z(]", cont_txt))
    joined_known = db.match(joined_name, panel=panel).canonical is not None
    alone_known = db.match(cont_txt, panel=panel).canonical is not None
    pend_known = db.match(pend_txt, panel=panel).canonical is not None
    if (joined_known and not alone_known) or (cont_starts_lower and not pend_upper):
        merged_first = Cell(list(pending.words) + list(first.words))
        synthetic = Line(line.page, [merged_first] + line.cells[1:], pending.top, line.bottom)
        return parse_row(synthetic, panel, pw, ph, skip_ranges, True)
    return None


def reconstruct(words_by_page: dict[int, list[Word]], page_sizes: dict[int, tuple[float, float]]) -> LayoutResult:
    """Full layout reconstruction for a document."""
    all_lines: list[Line] = []
    pre_lines: list[Line] = []
    for p in sorted(words_by_page):
        pre_lines.extend(build_lines(words_by_page[p], p, 1.0))
    adapter = choose_adapter(pre_lines)
    if adapter.gap_factor != 1.0:
        for p in sorted(words_by_page):
            all_lines.extend(build_lines(words_by_page[p], p, adapter.gap_factor))
    else:
        all_lines = pre_lines
    rows = parse_table(all_lines, page_sizes, adapter)
    return LayoutResult(adapter.name, all_lines, rows, page_sizes)
