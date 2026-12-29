"""Read a curriculum PDF into text plus a course list."""
import re

import pdfplumber

CODE = r"[A-Z]{2,6}[- ]?\d{2,4}[A-Z]?|\d{2}[A-Z]{2,5}\d{2,3}[A-Z]?"
LANGUAGE_CODES = {"LAN", "LANG"}
LINE_ROW = re.compile(rf"^\s*(?:\d{{1,2}}[.)]?\s+)?(?:(?:I|II|III|IV|V|VI|VII|VIII)\s+)?({CODE})\s+(.+?)\s+(\d{{1,2}})\s*$")


def read_pdf(file):
    """Return (full_text, tables)."""
    pages, tables = [], []
    with pdfplumber.open(file) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
            tables.extend(page.extract_tables() or [])
    return "\n".join(pages), tables


def category_of(text, keywords):
    low = f" {(text or '').lower()} "
    for category, words in keywords.items():
        if any(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", low) for w in words):
            return category
    return None


def _clean(cell):
    return re.sub(r"\s+", " ", str(cell or "")).strip()


def _columns(header):
    cols = {}
    for i, cell in enumerate(header):
        low = _clean(cell).lower()
        if "code" in low or re.fullmatch(r"(course|paper|subject)\s*(no|number)\.?", low):
            cols.setdefault("code", i)
        elif "credit" in low:
            cols.setdefault("credits", i)
        elif any(k in low for k in ("category", "type", "component", "part")):
            cols.setdefault("category", i)
        elif any(k in low for k in ("title", "course", "subject", "paper", "name")):
            cols.setdefault("title", i)
    return cols if {"code", "title", "credits"} <= cols.keys() else None


def _split_row(row, cols):
    """One table row may hold several courses (elective choices stacked in a cell)."""
    def lines(key):
        return [x.strip() for x in str(row[cols[key]] or "").split("\n") if x.strip()]

    codes, titles, credits = lines("code"), lines("title"), lines("credits")
    if len(codes) <= 1:
        return [(_clean(row[cols["code"]]), _clean(row[cols["title"]]), _clean(row[cols["credits"]]))]
    titles = [t for t in titles if not re.match(r"elective\b", t, re.I)]
    if len(titles) != len(codes):
        titles = [""] * len(codes)
    if len(credits) != len(codes):
        credits = (credits or [""]) * len(codes)
    return list(zip(codes, titles, credits))


def parse_courses(text, tables, keywords):
    """Return a list of dicts: Code, Title, Category, Credits."""
    courses, seen = [], set()

    def add(code, title, cat_text, credits):
        code = _clean(code)
        if not code or code in seen or code.lower().startswith("total"):
            return
        seen.add(code)
        number = re.search(r"\d+(\.\d+)?", _clean(credits))
        category = category_of(cat_text, keywords) or category_of(title, keywords)
        courses.append({"Code": code, "Title": _clean(title),
                        "Category": category or "Unclassified",
                        "Credits": float(number.group()) if number else 0.0})

    cols, language = None, 0
    for table in tables:
        found = _columns(table[0]) if table else None
        cols = found or cols  # a table continued on the next page has no header
        rows = table[1:] if found else table
        if not cols:
            continue
        for row in rows:
            if len(row) <= max(cols.values()):
                continue
            cat = row[cols["category"]] if "category" in cols else ""
            for code, title, credit in _split_row(row, cols):
                if code.upper() in LANGUAGE_CODES:  # one code shared by many language papers
                    language += 1
                    add(f"{code.upper()}-{language}", title, "language", credit)
                elif re.fullmatch(CODE, code):
                    add(code, title, cat, credit)

    if not courses:  # no usable table: read line by line
        for line in text.splitlines():
            m = LINE_ROW.match(line)
            if m:
                add(m.group(1), m.group(2), m.group(2), m.group(3))
    return courses


def _key(code):
    return re.sub(r"[\s-]", "", code).upper()


def _headed_blocks(text):
    """Syllabus written under headings such as 'COM 131 : Title' or 'COM 531 & 631 : Title'.
    A course described in two places (synopsis and detailed syllabus) gets both."""
    heading = re.compile(r"^[ \t]*([A-Z]{2,4})[ \t]?(\d{3}[A-Z]?)(?:[ \t]*&[ \t]*(\d{3}[A-Z]?))?[ \t]*:", re.M)
    stops = [m.start() for m in re.finditer(r"^[ \t]*(certificate courses|method of evaluation)\b", text, re.M | re.I)]
    hits = list(heading.finditer(text))
    found = {}
    for i, m in enumerate(hits):
        end = hits[i + 1].start() if i + 1 < len(hits) else len(text)
        end = min([end] + [s for s in stops if m.end() < s])
        for number in filter(None, (m.group(2), m.group(3))):
            key = m.group(1) + number
            found[key] = found.get(key, "") + text[m.start():end]
    return found


def course_blocks(text, codes):
    """Map course code -> the syllabus text written for that course."""
    blocks = {}
    markers = list(re.finditer(rf"(?:course|subject|paper)\s*code\s*[:\-\u2013]\s*({CODE})", text, re.I))
    for i, m in enumerate(markers):
        end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
        blocks[m.group(1).strip()] = text[m.start():end]
    if not codes:
        return blocks
    headed = _headed_blocks(text)
    # Fallback: split at every known code and keep the longest piece for each
    pattern = re.compile("|".join(rf"\b{re.escape(c)}\b" for c in sorted(codes, key=len, reverse=True)))
    hits = list(pattern.finditer(text))
    fallback = {}
    for i, m in enumerate(hits):
        end = next((h.start() for h in hits[i + 1:] if h.group() != m.group()), len(text))
        piece = text[m.start():end]
        if len(piece) > len(fallback.get(m.group(), "")):
            fallback[m.group()] = piece
    for code in codes:
        blocks.setdefault(code, headed.get(_key(code)) or fallback.get(code, ""))
    return blocks
