"""Patient identification, name normalisation and cross-report identity matching."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from rapidfuzz import fuzz

from .dates import age_between
from .layout import Line
from .models import Patient, Report

TITLES = r"(?:mr|mrs|ms|miss|master|mast|mst|baby|smt|shri|sri|shrimati|kumari|kum|late|mx|b/o|baby\s+of)"
_TITLE_RX = re.compile(rf"^\s*{TITLES}\b\.?\s*", re.I)
_REJECT_WORDS = re.compile(
    r"\b(dr|doctor|hospital|laborator(?:y|ies)|labs?|diagnostics?|clinic|centre|center|pathology|pvt|ltd|limited|healthcare|health|"
    r"services|referred|referring|consultant|physician|collected|collection|sample|specimen|report|page|address|phone|email)\b",
    re.I,
)
_BAD_PRECEDING = {
    "test", "hospital", "doctor", "dr", "lab", "laboratory", "referring", "ref", "consultant", "physician", "clinic", "referred",
    "collected", "sample", "parameter", "investigation", "report", "user", "centre", "center", "client", "branch", "organization",
    "company", "firm", "corporate", "analyte", "method", "specimen", "father", "mother", "husband", "guardian", "spouse", "relative",
    "technician", "pathologist", "signatory", "emergency", "contact", "insurance", "tpa", "bank", "pharmacy",
}
_LABEL_DEFS: list[tuple[str, str, float]] = [
    ("name", r"patient(?:'s|’s)?\s*name|name\s*of\s*(?:the\s*)?patient|pt\.?\s*name|patient\s*full\s*name", 0.98),
    ("name", r"patient(?!\s*(?:id|no|number|type|details|information|info|age|sex|gender|uhid))", 0.85),
    ("name", r"name", 0.80),
    ("age_sex", r"age\s*(?:/|&|and)\s*(?:sex|gender)|(?:sex|gender)\s*(?:/|&|and)\s*age", 1.0),
    ("age", r"age", 1.0),
    ("sex", r"sex|gender", 1.0),
    ("pid", r"uhid(?:\s*(?:no\.?|number))?|patient\s*(?:id|no\.?|number)|\bpid\b|mrn|reg(?:istration)?\.?\s*(?:no\.?|number|id)|mr\s*no\.?|ip\s*no\.?|op\s*no\.?|cr\s*no\.?|file\s*no\.?", 1.0),
    ("other", r"ref(?:erred|erring)?\.?\s*(?:by|doctor|dr\.?)|referral|consultant|physician|doctor(?:'s)?\s*name|collected\s*(?:at|by)|collection\s*(?:centre|center|point)|"
              r"hospital\s*name|lab\s*name|client\s*name|branch|lab\s*(?:no|id)\.?|sample\s*(?:id|no|type)\.?|specimen|barcode|accession\s*(?:no|id)?|visit\s*(?:id|no)|"
              r"bill\s*(?:no|date)|invoice|order\s*(?:id|no)|phone|mobile|contact|address|email|dob|date\s*of\s*birth|"
              r"(?:sample|specimen)?\s*(?:collection|collected|sampling)\s*(?:date|on|time)?|report(?:ed)?\s*(?:date|on|status)?|reporting\s*date|regist(?:ration|ered)\s*(?:date|on)?|received\s*(?:date|on)?|"
              r"authenti[cs]ated|released|printed|processed|source|client\s*code|location|ward|department|dept|type|tpa|insurance|panel|package|test\s*name", 0.0),
]
_ALL_LABEL_RX = re.compile(
    r"(?<![A-Za-z])(?:" + "|".join(f"(?P<l{i}>{rx})" for i, (_k, rx, _s) in enumerate(_LABEL_DEFS)) + r")(?![A-Za-z])\s*(?:[:\-–]|(?=\s))",
    re.I,
)

_LAB_KEYWORDS = re.compile(r"\b(labs?|laborator(?:y|ies)|diagnostics?|pathology|path\s*lab|healthcare|hospital|clinic|medical\s+centre|diagnostic\s+centre|scan\s+centre|imaging)\b", re.I)


@dataclass
class LabelHit:
    kind: str
    weight: float
    value: str
    line: Line
    label: str
    preceding: str


def _scan_line(line: Line) -> list[LabelHit]:
    text = line.gapped
    hits: list[LabelHit] = []
    ms = list(_ALL_LABEL_RX.finditer(text))
    for i, m in enumerate(ms):
        idx = next(j for j in range(len(_LABEL_DEFS)) if m.group(f"l{j}"))
        kind, _rx, weight = _LABEL_DEFS[idx]
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        value = text[m.end():end].strip(" :-–|\t")
        value = re.sub(r"\s{3,}", "  ", value).strip()
        pre = re.findall(r"[A-Za-z]+", text[:m.start()])
        preceding = pre[-1].lower() if pre else ""
        hits.append(LabelHit(kind, weight, value, line, m.group(0).strip(" :-–"), preceding))
    return hits


def clean_name_value(v: str) -> str:
    v = v.strip()
    v = re.split(r"\s{2,}|\s/\s|\|", v)[0]
    v = re.split(r"\b(?:s/o|d/o|w/o|c/o|son of|daughter of|wife of)\b", v, flags=re.I)[0]
    v = re.split(r"\b(?:age|sex|gender|uhid|dob|mobile|phone|ref|referred)\b", v, flags=re.I)[0]
    v = re.split(r"\d", v)[0]                         # age digits start
    v = re.sub(r"[^A-Za-z.'\-\s]", " ", v)
    v = re.sub(r"\s+(?:male|female|m|f)\s*$", "", v, flags=re.I)
    return re.sub(r"\s+", " ", v).strip(" .-'")


def name_is_plausible(v: str) -> bool:
    if not v or len(v) < 2 or len(v) > 60:
        return False
    if _REJECT_WORDS.search(v):
        return False
    toks = v.split()
    if len(toks) > 6:
        return False
    return sum(c.isalpha() for c in v) >= 2


def titlecase_name(s: str) -> str:
    def fix(tok: str) -> str:
        if re.fullmatch(r"[A-Za-z]\.?", tok):
            return tok.upper()
        parts = re.split(r"([-'])", tok)
        return "".join(p if p in "-'" else p[:1].upper() + p[1:].lower() for p in parts)
    return " ".join(fix(t) for t in s.split())


def normalise_name(raw: str) -> tuple[str, bool]:
    """Strip titles, collapse spaces, fix case. Returns (name, order_uncertain)."""
    s = clean_name_value(re.sub(r"\s+", " ", raw))
    for _ in range(2):
        s = _TITLE_RX.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    upper = s.isupper()
    toks = s.split()
    # SURNAME-first with trailing initial ("SHARMA RAHUL K") cannot be reordered safely: just flag it.
    uncertain = bool(len(toks) >= 3 and len(toks[-1].rstrip(".")) == 1 and upper) or (upper and len(toks) == 2 and False)
    if upper or s.islower() or not any(c.islower() for c in s):
        s = titlecase_name(s)
    else:
        s = " ".join(titlecase_name(t) if (t.isupper() or t.islower()) else t for t in s.split())
    return s, uncertain


def parse_age(text: str) -> tuple[Optional[float], str]:
    t = text.strip()
    m = re.search(r"(\d{1,3})\s*(?:y(?:ea)?rs?\.?|y\b)(?:\s*(\d{1,2})\s*(?:m(?:onths?|os?|ths?)?\b))?", t, re.I)
    if m:
        yrs = float(m.group(1)) + (float(m.group(2)) / 12.0 if m.group(2) else 0.0)
        return yrs, m.group(0).strip()
    m = re.search(r"(\d{1,2})\s*(?:months?|mths?|mos?)\b", t, re.I)
    if m:
        return float(m.group(1)) / 12.0, m.group(0).strip()
    m = re.search(r"(\d{1,3})\s*(?:days?|d)\b", t, re.I)
    if m:
        return float(m.group(1)) / 365.25, m.group(0).strip()
    m = re.fullmatch(r"\s*(\d{1,3})\s*", t)
    if m:
        return float(m.group(1)), m.group(1)
    m = re.match(r"\s*(\d{1,3})\b", t)
    if m and re.search(r"[/,]", t):
        return float(m.group(1)), m.group(1)
    return None, ""


def parse_sex(text: str) -> str:
    m = re.search(r"\b(female|male|f|m)\b", text, re.I)
    if not m:
        return ""
    return "F" if m.group(1).lower().startswith("f") else "M"


def _words_bbox(line: Line, needle_tokens: list[str], pw: float, ph: float):
    ws = line.words
    toks = [re.sub(r"[^A-Za-z]", "", t).lower() for t in needle_tokens if re.sub(r"[^A-Za-z]", "", t)]
    sel = [w for w in ws if re.sub(r"[^A-Za-z]", "", w.text).lower() in toks]
    if not sel:
        sel = ws
    pad = 0.004
    return (max(0, min(w.x0 for w in sel) / pw - pad), max(0, min(w.top for w in sel) / ph - pad),
            min(1, max(w.x1 for w in sel) / pw + pad), min(1, max(w.bottom for w in sel) / ph + pad))


def extract_patient(lines: list[Line], page_sizes: dict[int, tuple[float, float]]) -> Patient:
    """Header area of page 1 first, then the rest of the document."""
    p = Patient()
    if not lines:
        return p
    pages = sorted({l.page for l in lines})
    first = pages[0]
    ph1 = page_sizes.get(first, (595.0, 842.0))[1]

    def region(l: Line) -> int:
        if l.page == first and l.top < 0.45 * ph1:
            return 0
        if l.page == first:
            return 1
        return 2

    best: Optional[tuple[float, str, str, Line, str]] = None
    age_found = sex_found = pid_found = False
    for line in sorted(lines, key=lambda l: (region(l), l.page, l.top)):
        reg = region(line)
        for hit in _scan_line(line):
            if hit.kind == "name" and hit.preceding not in _BAD_PRECEDING:
                raw = hit.value
                cand = clean_name_value(raw)
                cand_norm = _TITLE_RX.sub("", cand).strip()
                if name_is_plausible(cand_norm):
                    score = hit.weight - (0.0 if reg == 0 else 0.12 if reg == 1 else 0.2)
                    if _TITLE_RX.match(cand):
                        score += 0.01
                    if best is None or score > best[0]:
                        best = (score, hit.label, raw, line, cand_norm)
            elif hit.kind == "age_sex" and not (age_found and sex_found):
                a, raw_a = parse_age(hit.value)
                s = parse_sex(hit.value)
                if a is not None and not age_found:
                    p.age_years, p.age_raw, age_found = a, raw_a, True
                if s and not sex_found:
                    p.sex, sex_found = s, True
            elif hit.kind == "age" and not age_found:
                a, raw_a = parse_age(hit.value)
                if a is not None and a <= 120:
                    p.age_years, p.age_raw, age_found = a, raw_a, True
                    if not sex_found:
                        s = parse_sex(hit.value)
                        if s and re.search(r"[/,]", hit.value):
                            p.sex, sex_found = s, True
            elif hit.kind == "sex" and not sex_found:
                s = parse_sex(hit.value[:12])
                if s:
                    p.sex, sex_found = s, True
            elif hit.kind == "pid" and not pid_found:
                m = re.match(r"([A-Za-z0-9][A-Za-z0-9\-/]{3,})", hit.value)
                if m:
                    p.patient_id, pid_found = m.group(1), True
    # free-text fallback: Mr./Mrs./Ms./Master/Baby prefix in the header
    if best is None:
        rx = re.compile(r"(?<![A-Za-z])(?:mr|mrs|ms|miss|master|baby|smt|shri|mst)\.?\s+([A-Za-z][A-Za-z.'\- ]{2,40})", re.I)
        for line in sorted(lines, key=lambda l: (region(l), l.page, l.top)):
            if region(line) > 1:
                continue
            m = rx.search(line.text)
            if m:
                cand = clean_name_value(m.group(1))
                prev = re.findall(r"[A-Za-z]+", line.text[:m.start()])
                if name_is_plausible(cand) and not (prev and prev[-1].lower() in _BAD_PRECEDING):
                    best = (0.6, "title prefix", m.group(0), line, cand)
                    break
    if best is not None:
        score, label, raw, line, cand = best
        norm, uncertain = normalise_name(clean_name_value(raw))
        pw, ph = page_sizes.get(line.page, (595.0, 842.0))
        p.name, p.name_raw, p.name_confidence = norm, clean_name_value(raw), max(0.0, min(1.0, score))
        p.name_source, p.name_page, p.name_order_uncertain = label, line.page, uncertain
        p.name_bbox = _words_bbox(line, clean_name_value(raw).split(), pw, ph)
    # lab name: top of page 1
    for line in sorted([l for l in lines if l.page == first], key=lambda l: l.top):
        if line.top > 0.22 * ph1:
            break
        t = line.text.strip()
        if _LAB_KEYWORDS.search(t) and not re.search(r"referred|collected|dr\.", t, re.I) and len(t) <= 80:
            p.lab = re.sub(r"\s+", " ", t)
            break
    if not p.lab:
        for line in lines:
            for hit in _scan_line(line):
                if hit.kind == "other" and re.match(r"lab\s*name", hit.label, re.I) and hit.value:
                    p.lab = hit.value[:80]
    return p


# ---------------------------------------------------------------------------------------------
# Identity matching
# ---------------------------------------------------------------------------------------------

def _tokens(name: str) -> list[str]:
    n = _TITLE_RX.sub("", name.lower())
    return [t for t in re.split(r"[\s.\-']+", n) if t]


def name_similarity(a: str, b: str) -> float:
    """0..100. Order-insensitive (SURNAME-first tolerant) and initial-aware."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    full_a = [t for t in ta if len(t) > 1]
    full_b = [t for t in tb if len(t) > 1]
    init_a = [t for t in ta if len(t) == 1]
    init_b = [t for t in tb if len(t) == 1]
    if not full_a or not full_b:       # names that are only initials
        return 100.0 * (len(set(ta) & set(tb)) / max(len(set(ta) | set(tb)), 1))

    def expand(inits: list[str], mine: list[str], other: list[str]) -> tuple[list[str], list[str]]:
        """Replace an initial by the other name's token that it abbreviates ('r' -> 'rahul')."""
        out, used, unmatched = list(mine), set(mine), []
        for ini in inits:
            hit = next((t for t in other if t.startswith(ini) and t not in used), None)
            if hit:
                out.append(hit)
                used.add(hit)
            else:
                unmatched.append(ini)
        return out, unmatched

    ea, un_a = expand(init_a, full_a, full_b)
    eb, un_b = expand(init_b, full_b, full_a)
    base = fuzz.token_sort_ratio(" ".join(ea), " ".join(eb))
    # Initials that match nothing: a conflict only when BOTH names carry initials (R vs K);
    # an extra middle initial on one side is just missing information on the other.
    penalty = 0.0
    if init_a and init_b:
        penalty += 12.0 * (len([i for i in un_a if i not in init_b]) + len([i for i in un_b if i not in init_a]))
    else:
        penalty += 2.0 * (len(un_a) + len(un_b))
    return max(0.0, base - penalty)


@dataclass
class MatchResult:
    decision: str                 # same | ask | different
    score: float
    reasons: list[str] = field(default_factory=list)


def compare_patients(a: Report, b: Report, same_at: float = 90.0, ask_at: float = 75.0) -> MatchResult:
    """>=90 and consistent age/sex => same; 75-90 => ask; <75 => different (ask what to do)."""
    pa, pb = a.patient, b.patient
    if not pa.name or not pb.name:
        return MatchResult("ask", 0.0, ["A patient name could not be read on one of the reports."])
    score = name_similarity(pa.name, pb.name)
    reasons: list[str] = []
    sex_ok = not pa.sex or not pb.sex or pa.sex == pb.sex
    if not sex_ok:
        reasons.append(f"Sex differs ({pa.sex} vs {pb.sex}).")
    age_ok = True
    if pa.age_years is not None and pb.age_years is not None:
        da, db = a.dates.used_date, b.dates.used_date
        elapsed = age_between(da, db) if da and db else 0.0
        older_first = (da or "") <= (db or "")
        expected = pa.age_years + elapsed if older_first else pa.age_years - elapsed
        # ages are printed in whole years, so allow rounding plus a little slack
        if abs(pb.age_years - expected) > 1.6:
            age_ok = False
            reasons.append(f"Age is inconsistent ({pa.age_raw or format(pa.age_years, 'g')} vs {pb.age_raw or format(pb.age_years, 'g')}) for the dates involved.")
    id_conflict = bool(pa.patient_id and pb.patient_id and pa.patient_id.lower() != pb.patient_id.lower())
    if id_conflict:
        reasons.append("Patient ID / UHID differs.")
    if score >= same_at and sex_ok and age_ok and not id_conflict:
        return MatchResult("same", score, [f"Name match {score:.0f}."])
    if score >= same_at:
        return MatchResult("ask", score, [f"Name match {score:.0f} but " + " ".join(reasons)])
    if score >= ask_at:
        return MatchResult("ask", score, [f"Name similarity {score:.0f} (between {ask_at:.0f} and {same_at:.0f})."] + reasons)
    if score >= ask_at - 1e-9:
        return MatchResult("ask", score, reasons)
    return MatchResult("different", score, [f"Names look different (similarity {score:.0f})."] + reasons)


@dataclass
class PatientGroup:
    members: list[int]            # indexes into the report list


@dataclass
class GroupingPlan:
    groups: list[PatientGroup]
    questions: list[dict]         # each: {"a": i, "b": j, "decision": ask|different, "score": s, "reasons": [...]}

    @property
    def needs_user(self) -> bool:
        return bool(self.questions)


def plan_grouping(reports: list[Report]) -> GroupingPlan:
    """Cluster reports by patient. Only 'same' decisions merge automatically; everything
    else becomes a question for the user: nothing is ever merged silently."""
    n = len(reports)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    questions: list[dict] = []
    for i in range(n):
        for j in range(i + 1, n):
            r = compare_patients(reports[i], reports[j])
            if r.decision == "same":
                parent[find(j)] = find(i)
            else:
                questions.append({"a": i, "b": j, "decision": r.decision, "score": r.score, "reasons": r.reasons})
    clusters: dict[int, list[int]] = {}
    for i in range(n):
        clusters.setdefault(find(i), []).append(i)
    groups = [PatientGroup(sorted(v)) for v in clusters.values()]
    groups.sort(key=lambda g: g.members[0])
    # Every non-'same' pair stays a question, even inside a cluster formed through a third
    # report: a chain A~B~C must not hide an A/C disagreement.
    return GroupingPlan(groups, questions)
