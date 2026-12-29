"""Compare the course list and syllabus text with the rules. Green / Yellow / Red."""
import json
import re
from collections import Counter
from pathlib import Path

GREEN, YELLOW, RED = "Compliant", "Partly compliant", "Non-compliant"
RANK = {GREEN: 0, YELLOW: 1, RED: 2}
RULES_PATH = Path(__file__).resolve().parent.parent / "rules" / "nep_rules.json"


def load_rules(path=RULES_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _has(pattern, text):
    return re.search(pattern, text, re.I) is not None


def check_objectives(block):
    objectives = _has(r"(learning|course)\s+objectives?|\bobjectives?\s*:|(objectives?|aim) of (this|the) "
                      r"(paper|course|subject)|(course|paper) aims? (at|to)|\bto (familiari[sz]e|enable|provide|impart|expose)\b", block)
    outcomes = _has(r"(learning|course)\s+outcomes?|\bCO\s?-?1\b", block)
    if objectives and outcomes:
        return GREEN, ""
    if objectives or outcomes:
        missing = "course/learning outcomes" if objectives else "learning objectives"
        return YELLOW, f"Consider adding {missing}."
    return RED, "Learning objectives and outcomes were not found. Please add them."


def check_materials(block):
    textbook = _has(r"text\s?-?books?|prescribed\s+books?|study\s+materials?|books\s+recommended|recommended\s+books", block)
    support = _has(r"reference\s+books?|books\s+for\s+reference|\breferences\b|suggested\s+readings?|e-?\s?resources|web\s?-?resources|SWAYAM|NPTEL", block)
    if textbook and support:
        return GREEN, ""
    if textbook or support:
        missing = "reference books or e-resources" if textbook else "a prescribed textbook"
        return YELLOW, f"Consider adding {missing}."
    return RED, "Study materials were not found. Please list textbooks and references."


def check_title(title, counts):
    if not title or len(title) < 3:
        return RED, "Course title is missing."
    if counts[title.lower()] > 1:
        return YELLOW, "Same title is used for more than one course."
    if _has(r"^(open |generic |discipline specific )?(elective|paper|course)[\s\-]*([ivx]+|\d+)?$", title):
        return YELLOW, "Title is generic. A descriptive title is suggested."
    return GREEN, ""


def check_credits(category, credits, rules):
    if not credits or credits <= 0:
        return RED, "Credits are not stated."
    band = rules["usual_course_credits"].get(category)
    if band is None:
        return YELLOW, "Course category could not be identified. Please state it."
    if not band[0] <= credits <= band[1]:
        return YELLOW, f"{credits:g} credits is outside the usual {band[0]}-{band[1]} for {category}. Please review."
    return GREEN, ""


def analyse(courses, blocks, full_text, degree, rules):
    """courses: list of dicts (Code, Title, Category, Credits)."""
    titles = Counter(c["Title"].lower() for c in courses)
    course_results = []
    for c in courses:
        block = blocks.get(c["Code"], "")
        checks = {
            "Objectives / Outcomes": check_objectives(block),
            "Credits": check_credits(c["Category"], c["Credits"], rules),
            "Title": check_title(c["Title"], titles),
            "Study materials": check_materials(block),
        }
        overall = max((s for s, _ in checks.values()), key=RANK.get)
        course_results.append({**c, "Objectives / Outcomes": checks["Objectives / Outcomes"][0],
                               "Credits_status": checks["Credits"][0], "Title_status": checks["Title"][0],
                               "Study materials": checks["Study materials"][0], "Overall": overall,
                               "Suggestions": " ".join(n for _, n in checks.values() if n)})

    spec = rules["degrees"][degree]
    programme = []

    def add(item, required, found, status, note):
        programme.append({"Check": item, "Expected": required, "Found": found,
                          "Status": status, "Suggestion": "" if status == GREEN else note})

    total = sum(c["Credits"] for c in courses)
    need = spec["total"]
    add("Total credits", f"at least {need}", f"{total:g}",
        GREEN if total >= need else YELLOW if total >= 0.95 * need else RED,
        f"Credits are short by {need - total:g}. The department may review the course structure.")

    by_category = Counter()
    for c in courses:
        by_category[c["Category"]] += c["Credits"]
    for category, minimum in spec["categories"].items():
        got = by_category[category]
        add(f"{category} credits", f"at least {minimum}", f"{got:g}",
            GREEN if got >= minimum else YELLOW if got > 0 else RED,
            f"Consider adding {minimum - got:g} credit(s) under {category}.")

    share = 100 * by_category["Major"] / total if total else 0
    limit = rules["major_share_percent"]
    add("Major share of total credits", f"at least {limit}%", f"{share:.1f}%",
        GREEN if share >= limit else YELLOW if share >= limit - 5 else RED,
        "A degree with a Major expects half the credits in that discipline.")

    exit_found = _has(r"multiple\s+(entry|exit)|entry\s+and\s+(multiple\s+)?exit|exit\s+option", full_text)
    add("Multiple entry and exit", "mentioned", "Yes" if exit_found else "Not found",
        GREEN if exit_found else YELLOW, "Consider stating the certificate / diploma exit options.")
    po = _has(r"program(me)?\s+(specific\s+)?outcomes?|\bP[S]?O\s?-?1\b", full_text)
    add("Programme outcomes", "stated", "Yes" if po else "Not found",
        GREEN if po else RED, "Please state the Programme Outcomes.")

    every = [p["Status"] for p in programme] + [c["Overall"] for c in course_results]
    tally = {s: every.count(s) for s in (GREEN, YELLOW, RED)}
    score = round(100 * (tally[GREEN] + 0.5 * tally[YELLOW]) / len(every)) if every else 0
    overall = max(every, key=RANK.get) if every else RED
    return {"degree": degree, "programme": programme, "courses": course_results,
            "tally": tally, "score": score, "overall": overall}


def pre_nep_year(text):
    """Return the syllabus year if the document dates itself before NEP 2020, else None."""
    years = re.findall(r"(?:syllabus|batch|academic year|w\.?e\.?f\.?)\D{0,10}\b(19\d\d|20[01]\d)\b", text, re.I)
    return max(years) if years and not re.search(r"\bNEP\b|national education policy", text, re.I) else None


def elective_alternatives(codes):
    """Codes like 541B are the second elective stream when 541A also exists."""
    have = set(codes)
    return {c for c in have if c.endswith("B") and c[:-1] + "A" in have}


def looks_postgraduate(text):
    head = text[:3000]
    pg = _has(r"\b(M\.\s?A\.|M\.\s?Sc|M\.\s?Com|MBA|MCA|post\s?-?graduate (degree|programme))", head)
    ug = _has(r"\b(B\.\s?A\.|B\.\s?Sc|B\.\s?Com|BBA|BCA|under\s?-?graduate)", head)
    return pg and not ug
