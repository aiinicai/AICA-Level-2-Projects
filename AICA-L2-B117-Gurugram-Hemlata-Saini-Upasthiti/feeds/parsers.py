"""
Readers for the evening daily-update Word file and the timesheet Excel file.
Pure Python: no database. The importers turn what these return into draft rows.

Daily update (Word)
-------------------
    Amarjit Rani                              ← name (the line just before "Work Done")
    Work Done | 07 December 2026            ← starts a block; date formats vary
    Project - Polaris Connect
    Team - Profiling Team 3 (12x Monitoring)
    Stand Up Call - 10 mins                 ← everything else is the update text
    ...
Also handled:
    "Amarjit Rani - Work Done | 7th Dec 2026" (name and Work Done on one line)
    chat noise ("Follow", "1 Reply", lone numbers), blank lines, line breaks inside a paragraph
    a team leader's post that lists several people:  "Work Done | 07 Dec 2026" followed by
    lines such as "1. Rina Mittal - Making 60" or "Rina Mittal: ..." → one block per person
Every non-empty line ends up either in a block or in `unused` (shown on the review screen).

Timesheet (Excel)
-----------------
Columns are found by header name, anywhere in the first 15 rows, so extra or re-ordered
columns are fine. Used: Employee Code, Employee, Date, Duration, Submitted Date, Status, Job,
Description. Duration may be 9.5, "9.5", "09:30", a time or a time span.
"""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from standup.parser import _MON, DATE_NUM, MONTH_BY_PREFIX, clean, find_date

NOISE = re.compile(r"^(?:\d+\s*(?:repl(?:y|ies))?|follow|following|reply|edited|seen|view \d+ more repl(?:y|ies))$", re.I)
WORK_DONE = re.compile(r"\bwork\s*done\b", re.I)
FIELD = re.compile(r"^\s*(project|project name|team|team name)\s*[:\-–|]\s*(.+)$", re.I)
PERSON_LINE = re.compile(r"^\s*(?:\d{1,3}[.)]\s*|[•\-–*]\s*)?([A-Z][A-Za-z.']+(?:\s+[A-Z][A-Za-z.']*){0,3})\s*[:\-–]\s*(.+)$")
NOT_NAMES = {"project", "team", "stand up", "standup", "stand up call", "team meeting", "making", "internal",
             "meeting", "total", "note", "notes", "target", "work done", "tasks", "task", "break", "training"}


@dataclass
class Block:
    name: str
    date: datetime.date | None
    date_text: str
    paragraph: int
    project: str = ""
    team: str = ""
    lines: list = field(default_factory=list)
    from_list: bool = False         # found inside a team leader's post
    work_done_dates: list = field(default_factory=list)   # all dates on the "Work Done" line

    @property
    def text(self):
        return "\n".join(self.lines)


@dataclass
class DailyFile:
    blocks: list
    unused: list                    # (paragraph, text) lines that are not part of any block


def _lines(path):
    """[(paragraph number, line)] with line breaks inside a paragraph split out."""
    import docx
    d = docx.Document(path)
    out = []
    n = 0
    for p in d.paragraphs:
        n += 1
        for part in p.text.replace("\r", "\n").replace("\x0b", "\n").split("\n"):
            out.append((n, part))
    for t in d.tables:
        for row in t.rows:
            for cell in row.cells:
                n += 1
                for part in cell.text.split("\n"):
                    out.append((n, part))
    return out


def _strip_noise(text):
    t = clean(text)
    t = re.sub(r"\s+(?:Follow|Following)\s*$", "", t, flags=re.I)
    return t.strip(" \t*")


def _looks_like_name(text):
    t = text.strip()
    if not t or len(t) > 60 or any(ch.isdigit() for ch in t) or ":" in t or "|" in t:
        return False
    words = t.split()
    if not 1 <= len(words) <= 5 or t.lower() in NOT_NAMES:
        return False
    return all(w[0].isupper() for w in words if w[0].isalpha())


def parse_daily_docx(path) -> DailyFile:
    raw = [(n, _strip_noise(t)) for n, t in _lines(path)]
    lines = [(n, t) for n, t in raw if t and not NOISE.match(t)]
    blocks, unused = [], []
    pending_name = None             # (n, text) of a possible name waiting for a Work Done line
    cur = None

    def close():
        nonlocal cur
        if cur is not None:
            for b in _split_team_post(cur):
                blocks.extend(split_by_dates(b))
        cur = None

    for i, (n, t) in enumerate(lines):
        if WORK_DONE.search(t):
            close()
            before = WORK_DONE.split(t)[0].strip(" -–:|")
            d, _ = find_date(t)
            name = before if _looks_like_name(before) else (pending_name[1] if pending_name else "")
            if pending_name and name != pending_name[1]:
                unused.append(pending_name)
            pending_name = None
            cur = Block(name=name, date=d, date_text=t, paragraph=n,
                        work_done_dates=dates_in(WORK_DONE.split(t)[-1], d or datetime.date.today()))
            if cur.date is None and cur.work_done_dates:
                cur.date = cur.work_done_dates[0]
            continue
        if cur is not None:
            m = FIELD.match(t)
            if m and m.group(1).lower().startswith("project") and not cur.project:
                cur.project = m.group(2).strip()
                continue
            if m and m.group(1).lower().startswith("team") and not cur.team:
                cur.team = m.group(2).strip()
                continue
            if _looks_like_name(t) and i + 1 < len(lines) and WORK_DONE.search(lines[i + 1][1]):
                close()
                pending_name = (n, t)
                continue
            cur.lines.append(t)
            continue
        if pending_name:
            unused.append(pending_name)
        pending_name = (n, t) if _looks_like_name(t) else None
        if pending_name is None:
            unused.append((n, t))
    close()
    if pending_name:
        unused.append(pending_name)
    return DailyFile(blocks, unused)


def _split_team_post(block: Block) -> list:
    """
    A block with no name of its own (a team leader's post) whose lines read "Name - work" is
    split into one block per person. Otherwise the block is returned as it is.
    """
    if block.name:
        return [block]
    people = []
    for line in block.lines:
        m = PERSON_LINE.match(line)
        if m and m.group(1).lower() not in NOT_NAMES:
            people.append(Block(name=m.group(1).strip(), date=block.date, date_text=block.date_text,
                                paragraph=block.paragraph, project=block.project, team=block.team,
                                lines=[m.group(2).strip()], from_list=True))
        elif people:
            people[-1].lines.append(line)
        else:
            return [block]          # not a list of people: keep it (the review shows "no name")
    return people or [block]


# ================================================================ several days in one update
# People sometimes give, in one update, the work of earlier days too:
#     Work Done | 03 Dec 2026
#     02 Dec: made 60 profiles            ← a line starting with a date opens that day's part
#     For 1st December - QC of 40
#     Today: made 70
# or name several days on the Work Done line ("Work Done | 1st to 3rd December 2026").
# Each day then becomes its own update, so each day counts as compliant.
DAY_MON = re.compile(r"(?<![\d/.-])(\d{1,2})(?:st|nd|rd|th)?(?:\s*(?:to|till|until|-|–)\s*(\d{1,2})(?:st|nd|rd|th)?)?"
                     r"[\s\-–.,/]*(?:of\s+)?" + _MON + r"(?:[\s\-–.,/']*(\d{4}))?", re.I)
NUM_RANGE = re.compile(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\s*(?:to|till|until|-|–)\s*(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})(?!\d)")
HEADER_LEAD = re.compile(r"^[\W_]*(?:(?:for|on|date|dated|update|updates|work|done|of|day|yesterday|today|previous|"
                         r"pending|the)\b[\W_]*)*$", re.I)
TODAY_HEAD = re.compile(r"^[\W_]*(?:for\s+)?today\b", re.I)
MAX_DAYS_BACK = 20               # an update may cover days up to 20 days back


def _year_for(day, month, year, ref):
    """A date without a year: the latest one that is not far after the reference date."""
    if year:
        return datetime.date(int(year), month, day)
    d = datetime.date(ref.year, month, day)
    return d.replace(year=ref.year - 1) if d > ref + datetime.timedelta(days=31) else d


def dates_found(text, ref):
    """[(start, end, [dates])] for each date or date range in the text, in order."""
    out = []
    for m in NUM_RANGE.finditer(text):
        try:
            a = datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            b = datetime.date(int(m.group(6)), int(m.group(5)), int(m.group(4)))
        except ValueError:
            continue
        out.append((m.start(), m.end(), _span(a, b)))
    for m in DATE_NUM.finditer(text):
        if any(s <= m.start() < e for s, e, _ in out):
            continue
        try:
            out.append((m.start(), m.end(), [datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))]))
        except ValueError:
            continue
    for m in DAY_MON.finditer(text):
        if any(s <= m.start() < e for s, e, _ in out):
            continue
        try:
            month = MONTH_BY_PREFIX[m.group(3).lower()[:3]]
            a = _year_for(int(m.group(1)), month, m.group(4), ref)
            b = _year_for(int(m.group(2)), month, m.group(4), ref) if m.group(2) else a
        except (KeyError, ValueError):
            continue
        out.append((m.start(), m.end(), _span(a, b)))
    return sorted(out)


def _span(a, b):
    if b < a or (b - a).days > MAX_DAYS_BACK:
        return [a]
    return [a + datetime.timedelta(days=i) for i in range((b - a).days + 1)]


def dates_in(text, ref):
    """Every date named in the text (ranges expanded), without repeats."""
    seen = []
    for _s, _e, ds in dates_found(text, ref):
        seen += [d for d in ds if d not in seen]
    return seen


def date_header(line, ref):
    """If the line starts with a date ("02 Dec: …", "For 1st December - …") → (dates, rest of line)."""
    found = dates_found(line, ref)
    if not found:
        return None
    s, e, ds = found[0]
    if s > 30 or not HEADER_LEAD.match(line[:s]):
        return None
    rest = line[e:].strip(" :-–|)(.,")
    return ds, rest


def split_by_dates(b: Block) -> list:
    """One block per day when the update covers several days; otherwise [b]."""
    ref = b.date or datetime.date.today()
    parts, cur = [], (None, [])                 # (dates or None, lines)
    for line in b.lines:
        h = date_header(line, ref)
        today = TODAY_HEAD.match(line)
        if h:
            parts.append(cur)
            cur = (h[0], [h[1]] if h[1] else [])
        elif today and cur[0] and b.date:        # "Today: …" after an earlier day's part
            parts.append(cur)
            rest = line[today.end():].strip(" :-–|)(.,")
            cur = ([b.date], [rest] if rest else [])
        else:
            cur[1].append(line)
    parts.append(cur)
    dated = [p for p in parts if p[0]]
    if not dated:
        if len(b.work_done_dates) > 1:          # "Work Done | 1st to 3rd December": same text for each day
            return [_copy(b, d, b.lines, f" (one of {len(b.work_done_dates)} days on the Work Done line)")
                    for d in b.work_done_dates]
        return [b]
    out = []
    lead = parts[0][1]
    if lead:                                    # lines before the first date heading: the update's own day
        out.append(_copy(b, b.date, lead, ""))
    for ds, lines in dated:
        for d in ds:
            out.append(_copy(b, d, lines or ["(no text)"], f" · part for {d:%d-%m-%Y}"))
    return out


def _copy(b, day, lines, note):
    return Block(name=b.name, date=day, date_text=(b.date_text + note)[:200], paragraph=b.paragraph,
                 project=b.project, team=b.team, lines=list(lines), from_list=b.from_list)


# ================================================================ timesheet
HEADERS = {
    "code": ("employee code", "emp code", "employee id", "emp id", "code"),
    "name": ("employee", "employee name", "name"),
    "date": ("date", "work date", "timesheet date"),
    "duration": ("duration", "hours", "time"),
    "submitted": ("submitted date", "submitted on", "submitted"),
    "status": ("status",),
    "job": ("job", "task"),
    "description": ("description", "remarks"),
}
JUNK = {"#name?", "#n/a", "#value!", "#ref!", "#div/0!", "n/a", "na", "-", "nil"}


def _norm(v):
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ")).strip().lower()


def _cell(v):
    if v is None:
        return None
    if isinstance(v, str):
        s = v.replace("\xa0", " ").strip()
        return None if not s or s.lower() in JUNK else s
    return v


def to_hours(v) -> Decimal | None:
    """9.5 / '9.5' / '09:30' / time(9,30) / timedelta → Decimal hours. None if it cannot be read."""
    v = _cell(v)
    if v is None:
        return None
    if isinstance(v, datetime.timedelta):
        return (Decimal(v.total_seconds()) / 3600).quantize(Decimal("0.01"))
    if isinstance(v, datetime.time):
        return (Decimal(v.hour) + Decimal(v.minute) / 60 + Decimal(v.second) / 3600).quantize(Decimal("0.01"))
    if isinstance(v, datetime.datetime):          # Excel sometimes turns 09:30 into 1900-01-01 09:30
        return to_hours(v.time())
    if isinstance(v, (int, float, Decimal)):
        d = Decimal(str(v))
        if 0 < d < 1 and isinstance(v, float):    # an Excel time stored as a fraction of a day
            d = d * 24
        return d.quantize(Decimal("0.01"))
    s = str(v).strip().lower().replace("hrs", "").replace("hours", "").replace("h", "").strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", s)
    if m:
        return (Decimal(m.group(1)) + Decimal(m.group(2)) / 60).quantize(Decimal("0.01"))
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def to_date(v):
    from core.dates import parse_date
    v = _cell(v)
    if v is None:
        return None
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    try:
        return parse_date(str(v))
    except ValueError:
        d, _ = find_date(str(v))
        return d


@dataclass
class TimesheetLine:
    excel_row: int
    code: str
    name: str
    date: datetime.date | None
    hours: Decimal | None
    submitted: bool
    status: str
    job: str
    description: str


@dataclass
class TimesheetFile:
    lines: list
    skipped: list                   # (excel row, why)
    missing_headers: list


def read_timesheet(path, skip_statuses=("rejected",)) -> TimesheetFile:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    head_idx, cols = None, {}
    for i, row in enumerate(rows[:15]):
        names = [_norm(v) for v in row]
        found = {}
        for key, options in HEADERS.items():
            for opt in options:
                if opt in names:
                    found[key] = names.index(opt)
                    break
        if "date" in found and "duration" in found and ("code" in found or "name" in found):
            head_idx, cols = i, found
            break
    if head_idx is None:
        return TimesheetFile([], [], ["Employee Code", "Date", "Duration"])
    missing = [label for key, label in (("code", "Employee Code"), ("submitted", "Submitted Date"))
               if key not in cols]
    skip = {s.strip().lower() for s in skip_statuses if s.strip()}
    lines, skipped = [], []

    def get(row, key):
        i = cols.get(key)
        return row[i] if i is not None and i < len(row) else None

    for i, row in enumerate(rows[head_idx + 1:], start=head_idx + 2):
        if not any(_cell(v) is not None for v in row):
            continue
        code = str(_cell(get(row, "code")) or "").strip().upper()
        name = str(_cell(get(row, "name")) or "").strip()
        status = str(_cell(get(row, "status")) or "").strip()
        submitted = _cell(get(row, "submitted")) is not None if "submitted" in cols else True
        d = to_date(get(row, "date"))
        h = to_hours(get(row, "duration"))
        if not code and not name:
            skipped.append((i, "No employee code or name"))
            continue
        if status.lower() in skip:
            skipped.append((i, f"Status '{status}'"))
            continue
        if not submitted:
            skipped.append((i, "Not submitted (Submitted Date is blank)"))
            continue
        if d is None:
            skipped.append((i, f"Date could not be read: {get(row, 'date')!r}"))
            continue
        if h is None:
            skipped.append((i, f"Duration could not be read: {get(row, 'duration')!r}"))
            continue
        lines.append(TimesheetLine(i, code, name, d, h, submitted, status,
                                   str(_cell(get(row, "job")) or ""), str(_cell(get(row, "description")) or "")))
    return TimesheetFile(lines, skipped, missing)
