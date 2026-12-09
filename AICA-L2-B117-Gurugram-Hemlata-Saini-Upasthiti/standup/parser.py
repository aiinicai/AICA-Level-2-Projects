"""
Reads a stand-up chat export (.docx) and turns it into posts and person lines.

Nothing here touches the database, so it can be tested on its own. The import
screen (standup/importer.py) then matches names to employees and decides what to save.

How a file is read
------------------
1. Every paragraph is split into lines (Word line breaks become separate lines).
2. A **post** starts at a poster name: a short, all-bold, name-like paragraph that
   follows an empty paragraph (or starts the file), e.g. "Ruchi Rekha" or
   "Gopal BV  Follow" (chat noise such as "Follow" is removed).
3. In each post:
   - the **date line** is the first line (of the first four) that holds a date;
     words such as "Daily Stand-Up Pointers", "Zoom Call" and "(Tuesday)" are
     removed and whatever is left (e.g. "Project Meadow") becomes the project line;
   - **project / team lines** are the lines before the first person, e.g.
     "Polaris Connect : Profiling Team 3 (12X Monitoring)";
   - **person lines** look like "Name - text", "Name: text", "Name – text", or a
     name on its own line followed by bullet lines ("2. Jagdish Kaur Ojas" /
     "- Entity Hero dashboard discussion");
   - a post with no person lines is a **self-post**: the poster is the person.
4. Every line ends up somewhere: as a person line, part of a person's text, the
   date / project line, an "unused line" shown in the review, or recognised
   chat noise ("1 Reply", "Forwarded"). Nothing is silently dropped.

How a person line is read
-------------------------
The text is split into a **yesterday part** ("Yesterday", "Last Working Day",
"On Monday", "On 30 Nov, 2026") and a **today part** (everything from "Today"
onwards, or the whole text if there is no yesterday part). The today part decides
the status for the post date; the yesterday part is compared later with what is
stored for that earlier day.
"""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------- text helpers
DASHES = "-–—‒―"
MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], start=1)}
WEEKDAYS = {d: i for i, d in enumerate(["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])}

NOISE_LINE = re.compile(r"^(\d+\s+repl(y|ies)|\d+|forwarded|follow|edited|added|see more|\W*)$", re.I)
CHAT_NOISE = re.compile(r"\s*\b(follow|following)\s*$", re.I)

# Words that never appear in a person's name. Used to tell "Current Hiring Positions: 6"
# or "Mumbai office relocation - arrangements" apart from "Amit Verma: Testing".
NON_NAME_WORDS = set("""
current hiring positions position candidate candidates emails email sent calls call conducted total
interviews interview today todays yesterday tasks task work working will team teams project projects
date login customer support associate associates analyst developer intern interns onboarding recruitment
training development documentation admin infrastructure coordination update updates review reviews adhoc
sourcing discussion discussions meeting meetings zoom pointers pointer standup stand daily followup testing
bug bugs fixes fix research new data file files activity activities target count making qc dm tool tools
report reports sheet mails and of for the in on with to at by from leaders leader manager managers monitoring
connect polaris client request requests audit special initiative initiatives services requirements engine design
finance human resources implementation office relocation travel bookings wifi other senior assistant marketing
shortlisted department head trackers tracker internal panel feedback ongoing prepare employee sprint issue issues
api ui qa ops devops weekly monthly status cases case profiling profile builder observer enhancement election
event tagging uploading review deck plan offer budget campus process final sample delivery mapping
products product science sales operations hr marketing
""".split())

PROJECT_WORDS = {"team", "project", "connect", "polaris", "monitoring", "associates", "associate", "leaders",
                 "initiative", "initiatives", "services", "requirements", "engine", "manager", "managers",
                 "profiling", "finance", "resources", "implementation", "design", "devops", "wmp", "sigma"}

BOILERPLATE = re.compile(
    r"\b(daily|stand[\s\-–]*ups?|standups?|pointers?|zoom\s*(call|meeting)|work\s*todo|login\s+for\s+the\s+day|"
    r"date|wfo|wfh|evening\s+shift|morning\s+shift|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
    re.I)


def clean(s: str) -> str:
    """Tidy one line: non-breaking spaces, tabs, zero-width characters, repeated spaces."""
    s = (s or "").replace("\xa0", " ").replace("\t", " ").replace("​", "").replace("﻿", "")
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- dates
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
DATE_DMY = re.compile(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?[\s\-–.,/]*" + _MON + r"[\s\-–.,/]*(\d{4})", re.I)
DATE_MDY = re.compile(_MON + r"[\s\-–.,]*(\d{1,2})(?:st|nd|rd|th)?(?!\d)[\s,\-–.]*(\d{4})", re.I)
DATE_NUM = re.compile(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})(?!\d)")


MONTH_BY_PREFIX = {name[:3]: num for name, num in MONTHS.items()}


def find_date(text: str):
    """First date in the text → (date, (start, end)) or (None, None). Day comes before month in numbers."""
    found = []
    for rx, kind in ((DATE_DMY, "dmy"), (DATE_MDY, "mdy"), (DATE_NUM, "num")):
        for m in rx.finditer(text):
            try:
                if kind == "dmy":
                    d = datetime.date(int(m.group(3)), MONTH_BY_PREFIX[m.group(2).lower()[:3]], int(m.group(1)))
                elif kind == "mdy":
                    d = datetime.date(int(m.group(3)), MONTH_BY_PREFIX[m.group(1).lower()[:3]], int(m.group(2)))
                else:
                    d = datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            except (KeyError, ValueError):
                continue
            found.append((m.start(), d, m.span()))
            break
    if not found:
        return None, None
    _, d, span = min(found, key=lambda f: f[0])
    return d, span


# ---------------------------------------------------------------- status from text
@dataclass
class Status:
    first: str = ""            # status code for the first half (or whole day)
    second: str = ""           # second half; same as first for a full day
    reason: str = ""           # plain-English why, shown in the review grid

    @property
    def label(self):
        if not self.first:
            return ""
        return self.first if self.first == self.second else f"{self.first}/{self.second}"


WORK_HINT = re.compile(r"[a-z]", re.I)
HALF_DAY = re.compile(r"\b(half[\s\-]?day|first\s+half|second\s+half|1st\s+half|2nd\s+half)\b", re.I)
UNTYPED_LEAVE = re.compile(r"\b(on[\s\-]*leave|leave|planned\s+leave|day\s+off|off\s+today|absent|not\s+available)\b", re.I)
UNCLEAR = re.compile(r"\b(not\s+well|unwell|personal\s+work|personal\s+reason|join(ing)?\s+late|will\s+be\s+late|"
                     r"emergency|hospital|doctor|travell?ing\s+home|out\s+of\s+station)\b", re.I)
LEAVE_CONTEXT = r"(?:\bon|\bis|\balso|\bin|\bwas|\bbe|\btaking|\btake|\bapplied|\bavail(?:ed|ing)?|[-–:(])\s*"


def default_keywords():
    """Leave keywords when no database is at hand (tests). Normally read from LeaveType."""
    return {
        "EL": ["earned leave", "EL", "privilege leave"], "CL": ["casual leave", "CL"],
        "SL": ["sick leave", "SL", "on sick", "medical leave"], "M": ["menstrual leave", "menstrual", "period leave"],
        "CO": ["comp off", "comp-off", "compoff", "compensatory off", "compensatory", "CO"],
        "BL": ["bereavement leave", "bereavement", "BL"], "PL": ["paternity leave", "paternity", "PL"],
        "ML": ["maternity leave", "maternity", "ML"],
        "UL": ["unpaid leave", "unpaid", "LWP", "leave without pay", "loss of pay", "LOP", "UL"],
    }


def find_leave(text: str, keywords: dict, bare_codes=False):
    """
    The leave code mentioned in the text, or None.
    Phrases ("earned leave", "maternity") count anywhere. Short codes ("EL", "ML") count only
    in leave context — "on EL", "is on ML", "Today's on BL", "EL." on its own — so that
    "ML TM design" (machine learning) is not read as maternity leave.
    """
    hits = []
    for code, words in keywords.items():
        for w in words:
            if not w:
                continue
            if w.isupper() and len(w) <= 4 and " " not in w and bare_codes:
                m = re.search(r"(?<![A-Za-z])" + re.escape(w) + r"(?![A-Za-z])", text)
            elif w.isupper() and len(w) <= 4 and " " not in w:          # a short code: needs leave context
                rx = re.compile(LEAVE_CONTEXT + re.escape(w) + r"(?![A-Za-z])(?!\s+(?:design|model|team|tm)\b)")
                m = rx.search(text) or re.match(r"^\W*" + re.escape(w) + r"\W*$", text)
            else:
                m = re.search(r"(?<![a-z])" + re.escape(w.lower()) + r"(?![a-z])", text.lower())
            if m:
                hits.append((m.start(), -len(w), code))
    return min(hits)[2] if hits else None


def classify(text: str, keywords: dict) -> Status:
    """Status for one part of a line (normally the today part)."""
    t = clean(text)
    if not t or not WORK_HINT.search(t):
        return Status("EX", "EX", "No details given")
    code = find_leave(t, keywords)
    if HALF_DAY.search(t):
        code = code or find_leave(t, keywords, bare_codes=True)     # "half day CL"
        if code:
            return Status(code, "P", f"Half day {code}")
        return Status("EX", "EX", "Half day without a leave type")
    if code:
        return Status(code, code, f"Leave: {code}")
    if UNCLEAR.search(t):
        return Status("EX", "EX", "Unclear wording — please check")
    if UNTYPED_LEAVE.search(t) and not re.search(r"\b(target|did|will\s+do|working\s+on|work\s+on)\b", t, re.I):
        return Status("EX", "EX", "Leave without a type")
    return Status("P", "P", "Working")


# ---------------------------------------------------------------- yesterday / today split
YESTERDAY = re.compile(
    r"\b(y?esterday|last\s+working\s+day|lwd|on\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
    r"on\s+\d{1,2}(?:st|nd|rd|th)?\s+" + _MON + r"(?:[\s,]+\d{4})?)\b", re.I)
TODAY = re.compile(r"\b(today|todays|today['’]s|today['’]?\s*s|tomorrow|target\s+is|will\s+(?:do|be|work|continue))\b", re.I)


@dataclass
class Split:
    today: str
    yesterday: str = ""
    ref: str = ""              # "" (no yesterday part), "previous", "weekday:<0-6>", "date:<iso>"


def split_days(text: str) -> Split:
    """Split "Yesterday did 40 QC. Today's target is 45" into its two parts."""
    y = YESTERDAY.search(text)
    if not y or y.start() > 3:          # the yesterday marker must open the text
        return Split(today=text)
    rest = text[y.end():]
    t = TODAY.search(rest)
    yesterday = rest[:t.start()] if t else rest
    today = rest[t.start():] if t else ""
    word = y.group(0).lower()
    ref = "previous"
    for name, num in WEEKDAYS.items():
        if name in word:
            ref = f"weekday:{num}"
    d, _ = find_date(y.group(0) + " " + rest[:12])
    if word.startswith("on ") and d:
        ref = f"date:{d.isoformat()}"
    return Split(today=today.strip(" ,.;"), yesterday=yesterday.strip(" ,.;"), ref=ref)


# ---------------------------------------------------------------- person lines
NUMBERING = re.compile(r"^\s*(?:\(?\d{1,2}\s*[.)]|\d{1,2}\s+(?=[A-Z])|[-–•*·▪]+|\*)\s*")
NAME_TOKEN = re.compile(r"^[A-Za-z][A-Za-z.'’]*$")
PERSON = re.compile(r"^(?P<name>[A-Za-z][A-Za-z.'’ ]{0,60}?)\s*(?:\s[-–—]+\s?|[-–—]+\s|[-–—]+(?=[A-Z])|:-|:|\s[-–—]+$|[-–—]{1,2}(?=\s*\S))\s*(?P<text>.*)$")
TAGS = re.compile(r"\((?:wfo|wfh|work from (?:home|office)|office|home)\)", re.I)


def name_like(name: str, strict=True) -> bool:
    """Could this be a person's name? 1–5 words, letters only, no ordinary words."""
    toks = [t for t in re.split(r"\s+", name.strip()) if t]
    if not 1 <= len(toks) <= 5 or not toks[0][:1].isupper():
        return False
    for t in toks:
        if not NAME_TOKEN.match(t):
            return False
        if t.lower().strip(".'’") in NON_NAME_WORDS:
            return False
    if strict and any(t[:1].islower() and len(t) > 2 for t in toks[1:]):
        return False
    return True


def has_status_words(text: str) -> bool:
    return bool(YESTERDAY.search(text[:20]) or TODAY.search(text) or UNTYPED_LEAVE.search(text)
                or re.search(r"\b(target|did|working|work|maternity|leave)\b", text, re.I))


@dataclass
class LineInfo:
    kind: str           # person | name_only | bullet | text | noise
    name: str = ""
    text: str = ""
    raw: str = ""


def read_line(raw: str) -> LineInfo:
    s = clean(raw)
    if not s or NOISE_LINE.match(s):
        return LineInfo("noise", raw=raw)
    bullet = bool(re.match(r"^[-–•*·▪]", s)) and not re.match(r"^[-–]\s*[A-Z][a-z]+(\s+[A-Z][a-z.]+)*\s*(:|\s[-–])", s)
    body = NUMBERING.sub("", s, count=1)
    body = TAGS.sub("", body).strip()
    if bullet:
        return LineInfo("bullet", text=s.lstrip("-–•*·▪ ").strip(), raw=raw)
    m = PERSON.match(body)
    if m and m.group("name").strip():
        name = CHAT_NOISE.sub("", m.group("name")).strip(" .")
        text = m.group("text").strip()
        strict = not has_status_words(text)
        if name_like(name, strict=strict) and (not text or re.search(r"[A-Za-z]{2,}", text)):
            return LineInfo("person", name=name, text=text, raw=raw)
    plain = body.rstrip(" :").strip()
    if name_like(plain) and len(plain) <= 40:
        return LineInfo("name_only", name=plain.strip(" ."), raw=raw)
    return LineInfo("text", text=s, raw=raw)


# ---------------------------------------------------------------- posts
@dataclass
class Entry:
    """One person's update in a post."""
    name: str                       # name as written (chat noise removed)
    text: str                       # everything after the name
    raw_lines: list = field(default_factory=list)
    is_self: bool = False           # self-post: the poster is the person
    today: str = ""
    yesterday: str = ""
    yesterday_ref: str = ""
    status: Status = field(default_factory=Status)
    yesterday_status: Status | None = None
    flags: list = field(default_factory=list)


@dataclass
class Post:
    poster: str
    paragraph: int                   # paragraph number in the Word file (1-based), for reference
    date: datetime.date | None = None
    date_text: str = ""
    project: str = ""
    entries: list = field(default_factory=list)
    unused: list = field(default_factory=list)      # lines not used as a person or project
    header_lines: list = field(default_factory=list)  # date line, project lines (as written)
    flags: list = field(default_factory=list)


@dataclass
class ParsedFile:
    posts: list
    noise: list                      # (paragraph, text) recognised as chat noise
    orphan_lines: list               # lines before the first poster

    @property
    def entries(self):
        return [(p, e) for p in self.posts for e in p.entries]


def _paragraphs(path_or_file):
    """[(index, text, all_bold)] for every paragraph in the document (tables included, row by row)."""
    import docx
    doc = docx.Document(path_or_file)
    out = []
    body = doc.element.body
    i = 0
    for child in body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            p = docx.text.paragraph.Paragraph(child, doc)
            i += 1
            runs = [r for r in p.runs if r.text.strip()]
            out.append((i, p.text, bool(runs) and all(r.bold for r in runs)))
        elif tag == "tbl":
            t = docx.table.Table(child, doc)
            for row in t.rows:
                i += 1
                cells = []
                for c in row.cells:
                    if c.text.strip() and c.text.strip() not in cells:
                        cells.append(c.text.strip())
                out.append((i, " - ".join(cells), False))
    return out


def poster_name(text: str):
    """'Gopal BV  Follow' → 'Gopal BV'; None if the text is not a poster line."""
    s = CHAT_NOISE.sub("", clean(text)).strip(" .")
    if "\n" in text.strip() or not s or re.search(r"\d", s):
        return None
    return s if name_like(s, strict=False) else None


def parse_docx(path_or_file, keywords=None) -> ParsedFile:
    keywords = keywords or default_keywords()
    paras = _paragraphs(path_or_file)
    posts, noise, orphans = [], [], []
    current = None
    prev_blank = True
    for idx, text, bold in paras:
        name = poster_name(text) if bold and prev_blank else None
        if name:
            current = Post(poster=name, paragraph=idx)
            posts.append(current)
            current._lines = []
        else:
            for line in text.replace("\x0b", "\n").split("\n"):
                if current is None:
                    if clean(line):
                        orphans.append((idx, clean(line)))
                    continue
                current._lines.append((idx, line))
        prev_blank = not clean(text) or bool(NOISE_LINE.match(clean(text)))
    for p in posts:
        _build_post(p, p._lines, noise, keywords)
        del p._lines
    return ParsedFile(posts=posts, noise=noise, orphan_lines=orphans)


def _strip_header(line: str, span):
    """Date line minus the date and boilerplate words → what is left (often a project name)."""
    s = line[:span[0]] + " " + line[span[1]:] if span else line
    s = re.sub(r"\d{1,2}[:.]\d{2}\s*(am|pm)?", " ", s, flags=re.I)
    s = BOILERPLATE.sub(" ", s)
    for _ in range(3):
        s = re.sub(r"\(\s*[,.]?\s*\)", " ", s)                  # brackets left empty
    s = re.sub(r"\s*([|:])[\s|:]*", r" \1 ", s)                  # tidy separators
    s = clean(s)
    s = re.sub(r"^[\s\-–—,.|:*]+|[\s\-–—,.|:*(]+$", "", s)       # separators at either end
    s = re.sub(r"(\s[-–—|:])+\s", lambda m: m.group(0)[:3], s)     # repeated separators
    if s.count("(") > s.count(")"):
        s += ")"
    return s if re.search(r"[A-Za-z]{3,}", s) else ""


def _build_post(post: Post, lines, noise, keywords):
    infos = []
    for idx, raw in lines:
        s = clean(raw)
        if not s:
            continue
        if NOISE_LINE.match(s):
            noise.append((idx, s))
            continue
        infos.append((idx, s))

    # ---- date line (first of the first four lines that holds a date)
    header_extra = []
    for k, (idx, s) in enumerate(infos[:4]):
        d, span = find_date(s)
        if d and not read_line(s).kind == "person" or (d and k == 0):
            post.date, post.date_text = d, s
            post.header_lines.append(s)
            rest = _strip_header(s, span)
            # "Deepti Kailash01 Dec 2026, 10:20 AM" — forwarded header carrying the poster's name
            if rest and rest.lower().replace(" ", "") != post.poster.lower().replace(" ", ""):
                header_extra.append(rest)
            infos = infos[:k] + infos[k + 1:]
            # lines before the date line ("Forwarded", "Login for the day") are header lines too
            for _, before in infos[:k]:
                (post.unused if _strip_header(before, None) else post.header_lines).append(before)
            infos = infos[k:]
            break
    if post.date is None:
        post.flags.append("No date found in this post")

    # ---- classify the remaining lines
    parsed = [(idx, s, read_line(s)) for idx, s in infos]

    # a name on its own line only counts as a person when bullet / text lines follow it
    for i, (idx, s, li) in enumerate(parsed):
        if li.kind == "name_only":
            nxt = parsed[i + 1][2] if i + 1 < len(parsed) else None
            followed = nxt is not None and nxt.kind in ("bullet", "text")
            if not followed:
                parsed[i] = (idx, s, LineInfo("text", text=s, raw=s))

    # ---- project lines: before the first person, lines that name a project / team
    first_person = next((i for i, (_, _, li) in enumerate(parsed) if li.kind in ("person", "name_only")
                         and not _looks_like_project(li.name)), None)
    project_parts = list(header_extra)
    head = parsed[:first_person] if first_person is not None else []
    body = parsed[first_person:] if first_person is not None else parsed
    for idx, line, li in head:
        s = line
        d, span = find_date(s)
        if d:
            s = _strip_header(s, span)
            if not s:
                post.header_lines.append(line)      # a repeated date line
                continue
            li = read_line(s)
        if (not project_parts and not re.search(r"\d", s) and len(s.split()) <= 8 and li.kind != "bullet") \
                or (_looks_like_project(s) and len(s) <= 90):
            project_parts.append(s.lstrip("*").strip())
            post.header_lines.append(line)
        else:
            post.unused.append(line)
    if first_person is None:
        # self-post: everything after the header is the poster's own update
        lines_after = [s for _, s, li in parsed]
        if not head and lines_after and not project_parts:
            first = parsed[0][2] if parsed else None
            if first and first.kind == "text" and _looks_like_project(parsed[0][1]) and len(parsed) > 1:
                project_parts.append(parsed[0][1])
                post.header_lines.append(parsed[0][1])
                lines_after = lines_after[1:]
        post.project = " · ".join(dict.fromkeys(p for p in project_parts if p))
        e = Entry(name=post.poster, text=" ".join(lines_after), raw_lines=lines_after, is_self=True)
        if not lines_after:
            e.flags.append("Self-post with no text")
        _read_entry(e, keywords)
        post.entries.append(e)
        return
    post.project = " · ".join(dict.fromkeys(p for p in project_parts if p))

    # ---- people
    current = None
    for idx, s, li in body:
        if li.kind in ("person", "name_only") and not (current and li.kind == "person" and _is_continuation(current, li)):
            current = Entry(name=li.name, text=li.text, raw_lines=[s])
            post.entries.append(current)
        else:
            part = li.text or s
            current.text = (current.text + " " + part).strip() if current.text else part
            current.raw_lines.append(s)
    for e in post.entries:
        _read_entry(e, keywords)


def _looks_like_project(text: str) -> bool:
    words = {w.lower() for w in re.findall(r"[A-Za-z]+", text)}
    return bool(words & PROJECT_WORDS)


def _is_continuation(current: Entry, li: LineInfo) -> bool:
    """
    Inside a bullet block ("01) Gaurav (WFO)" followed by tasks), a line such as
    "Mumbai office relocation - arrangements" is part of the task list, not a new person.
    """
    starts_with_name_only = len(current.raw_lines) > 0 and not current.text.strip()
    return (starts_with_name_only or len(current.raw_lines) > 1) and not has_status_words(li.text) \
        and not name_like(li.name, strict=True)


def _read_entry(e: Entry, keywords):
    e.text = clean(e.text)
    sp = split_days(e.text)
    e.today, e.yesterday, e.yesterday_ref = sp.today, sp.yesterday, sp.ref
    if sp.ref and not sp.today:
        e.status = Status("EX", "EX", "Only yesterday's work was given")
        e.flags.append("No 'today' part")
    else:
        e.status = classify(sp.today, keywords)
    if sp.yesterday:
        e.yesterday_status = classify(sp.yesterday, keywords)
    if not e.text:
        e.flags.append("No text after the name")


def resolve_yesterday(post_date: datetime.date, ref: str, previous_working_day):
    """The date the yesterday part refers to. previous_working_day(date) comes from the company calendar."""
    if not ref or not post_date:
        return None
    if ref == "previous":
        return previous_working_day(post_date)
    if ref.startswith("weekday:"):
        wd = int(ref.split(":")[1])
        back = (post_date.weekday() - wd) % 7 or 7
        return post_date - datetime.timedelta(days=back)
    if ref.startswith("date:"):
        return datetime.date.fromisoformat(ref[5:])
    return None
