"""Bring existing tasks in from an Excel (or CSV) file made from the template."""
import csv
import io
import re
from datetime import date, datetime, time

from .recurrence import FREQUENCIES

HEAD = ["Member", "Task", "Session", "Time", "Must do?", "Repeat", "Weekdays", "Every", "Unit", "Start date", "End date", "Reminder"]
MEMBER_HEAD = ["Name", "Gender", "Age", "Role", "WhatsApp"]
MAX_ROWS, MAX_BYTES = 2000, 2_000_000

REPEAT = {
    "daily": "daily", "every day": "daily", "everyday": "daily",
    "alternate": "alternate", "alternate day": "alternate", "alternate days": "alternate", "every other day": "alternate",
    "weekly": "weekly", "every week": "weekly",
    "every 15 days": "every15", "15 days": "every15", "fortnightly": "every15",
    "monthly": "monthly", "every month": "monthly", "quarterly": "quarterly", "every 3 months": "quarterly",
    "once": "once", "one time": "once", "one-time": "once", "custom": "custom",
}
DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
YES, NO = {"yes", "y", "must", "must do", "true", "1", "compulsory"}, {"no", "n", "optional", "false", "0"}


class Bad(Exception):
    pass


def _s(v) -> str:
    return "" if v is None else str(v).strip()


def _time(v) -> str:
    if v in (None, ""):
        return ""
    if isinstance(v, datetime):
        v = v.time()
    if isinstance(v, time):
        return f"{v.hour:02d}:{v.minute:02d}"
    t = _s(v).lower().replace(".", ":")
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t)
    if not m:
        raise Bad(f"Time '{_s(v)}' is not understood (use 07:30 or 7:30 pm)")
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    if h > 23 or mi > 59:
        raise Bad(f"Time '{_s(v)}' is not a real time")
    return f"{h:02d}:{mi:02d}"


def _date(v, default: str | None):
    if v in (None, ""):
        return default
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, date):
        d = v
    else:
        t = _s(v)
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%b-%Y", "%d %b %Y"):
            try:
                d = datetime.strptime(t, fmt).date()
                break
            except ValueError:
                continue
        else:
            raise Bad(f"Date '{t}' is not understood (use 2026-12-31 or 31-12-2026)")
    if not 2000 <= d.year <= 2100:
        raise Bad(f"Date {d.isoformat()} looks wrong")
    return d.isoformat()


def _reminder(v):
    t = _s(v).lower()
    if not t:
        return None
    if t in ("off", "no", "none"):
        return -1
    if t in ("at time", "on time", "0", "at the time"):
        return 0
    m = re.fullmatch(r"(\d+)\s*(min|mins|minutes|minute|m|hour|hours|hr|h)?", t)
    if not m:
        raise Bad(f"Reminder '{_s(v)}' is not understood (Off, At time, 10 min, 1 hour)")
    n = int(m.group(1)) * (60 if (m.group(2) or "").startswith("h") else 1)
    if n > 720:
        raise Bad("Reminder can be at most 12 hours before")
    return n


_FULL = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
         "mon": 0, "tue": 1, "tues": 1, "wed": 2, "thu": 3, "thur": 3, "thurs": 3, "fri": 4, "sat": 5, "sun": 6}


def _weekdays(text: str) -> list[int]:
    """'Mon, Thu'  'Mon-Fri'  'Sat Sun'  'weekdays'  'weekends' -> list of 0-6."""
    t = text.lower().replace(" to ", "-").replace("–", "-")
    t = re.sub(r"\s*-\s*", "-", t)
    out = []
    for w in re.split(r"[,\s/&]+", t):
        if not w or w == "and":
            continue
        if w in ("weekdays", "weekday"):
            out += [0, 1, 2, 3, 4]
        elif w in ("weekends", "weekend"):
            out += [5, 6]
        elif "-" in w:
            a, _, b = w.partition("-")
            if a not in _FULL or b not in _FULL:
                raise Bad(f"Weekday range '{w}' is not understood (like Mon-Fri)")
            i = _FULL[a]
            while True:
                out.append(i)
                if i == _FULL[b]:
                    break
                i = (i + 1) % 7
        elif w in _FULL:
            out.append(_FULL[w])
        else:
            raise Bad(f"Weekday '{w}' is not understood (Mon, Tue, Wed, Thu, Fri, Sat, Sun)")
    return out


def parse_row(raw: dict, known_members: dict, today: str) -> dict:
    """raw: header -> value. Returns the task fields; raises Bad with a plain message."""
    title = _s(raw.get("Task"))
    if not title:
        raise Bad("Task name is empty")
    if len(title) > 120:
        raise Bad("Task name is longer than 120 letters")
    name = _s(raw.get("Member"))
    if not name:
        raise Bad("Member is empty")
    key = name.lower()
    if key not in known_members:
        raise Bad(f"Unknown member '{name}'. Add the person in the Members sheet or in the app first")
    tm = _time(raw.get("Time"))
    sess = _s(raw.get("Session")).lower()
    if not sess:
        if not tm:
            raise Bad("Session is empty (Morning, Afternoon or Evening), and there is no time to guess from")
        h = int(tm[:2])
        sess = "morning" if h < 12 else "afternoon" if h < 17 else "evening"
    if sess not in ("morning", "afternoon", "evening"):
        raise Bad(f"Session '{_s(raw.get('Session'))}' must be Morning, Afternoon or Evening")
    must = _s(raw.get("Must do?")).lower()
    if must and must not in YES | NO:
        raise Bad(f"Must do? '{_s(raw.get('Must do?'))}' must be Yes or No")
    rep = _s(raw.get("Repeat")).lower() or "daily"
    ft = REPEAT.get(rep)
    if not ft:
        raise Bad(f"Repeat '{_s(raw.get('Repeat'))}' is not one of: Daily, Alternate days, Weekly, Every 15 days, Monthly, Quarterly, Once, Custom")
    days, interval, unit = "", 1, "days"
    wk = _s(raw.get("Weekdays"))
    if wk:
        picked = _weekdays(wk)
        days = ",".join(str(i) for i in sorted(set(picked)))
        if ft == "daily" and rep == "daily" and not _s(raw.get("Repeat")):
            ft = "weekly"                                    # weekdays given, repeat left empty: weekly on those days
        elif ft != "weekly":
            raise Bad("Weekdays only work with Repeat = Weekly")
    if ft == "custom":
        try:
            interval = int(float(_s(raw.get("Every")) or 0))
        except ValueError:
            interval = 0
        unit = _s(raw.get("Unit")).lower().rstrip("s") + "s"
        if not 1 <= interval <= 365 or unit not in ("days", "weeks", "months"):
            raise Bad("Custom repeat needs Every (a number, 1-365) and Unit (days, weeks or months)")
    start = _date(raw.get("Start date"), today)
    end = _date(raw.get("End date"), None)
    if end and end < start:
        raise Bad("End date is before the start date")
    if ft == "weekly" and not days:
        days = str(date.fromisoformat(start).weekday())
    return dict(member=known_members[key], title=title, session=sess, time=tm, must_do=0 if must in NO else 1, freq_type=ft,
                freq_interval=interval, freq_unit=unit, freq_days=days if ft == "weekly" else "", start_date=start, end_date=end,
                remind_before=_reminder(raw.get("Reminder")))


def _rows_from_file(name: str, data: bytes):
    """-> (task_rows [(line, dict)], member_rows [(line, dict)])"""
    if len(data) > MAX_BYTES:
        raise Bad("The file is too big (limit 2 MB)")
    if name.lower().endswith(".csv"):
        text = data.decode("utf-8-sig", errors="replace")
        rows = list(csv.reader(io.StringIO(text)))
        tasks = _dicts(rows)
        return tasks, []
    try:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception:
        raise Bad("This does not look like an Excel file. Please use the template (.xlsx)")
    sheets = {ws.title.lower(): ws for ws in wb.worksheets}
    if "tasks" not in sheets:
        raise Bad("The file has no sheet named 'Tasks'. Please start from the template")
    tasks = _dicts([list(r) for r in sheets["tasks"].iter_rows(values_only=True)])
    members = _dicts([list(r) for r in sheets["members"].iter_rows(values_only=True)], MEMBER_HEAD) if "members" in sheets else []
    return tasks, members


def _dicts(rows, head=HEAD):
    if not rows:
        return []
    hdr = [_s(h) for h in rows[0]]
    low = {h.lower(): i for i, h in enumerate(hdr)}
    need = [h for h in head[:2]]
    if any(h.lower() not in low for h in need):
        raise Bad(f"The first row must have the headings {', '.join(head)}. Please use the template")
    out = []
    for n, r in enumerate(rows[1:], start=2):
        d = {h: (r[low[h.lower()]] if h.lower() in low and low[h.lower()] < len(r) else None) for h in head}
        if all(_s(v) == "" for v in d.values()):
            continue
        out.append((n, d))
    if len(out) > MAX_ROWS:
        raise Bad(f"Too many rows (limit {MAX_ROWS})")
    return out


def analyse(conn, filename: str, data: bytes, today: str | None = None) -> dict:
    """Check everything, change nothing."""
    today = today or date.today().isoformat()
    tasks, mrows = _rows_from_file(filename, data)
    existing = {r["name"].lower(): r["id"] for r in conn.execute("SELECT id, name FROM members")}
    known = {k: k for k in existing}
    new_members, member_errors = [], []
    for n, d in mrows:
        nm = _s(d.get("Name"))
        if not nm:
            member_errors.append({"line": n, "error": "Member name is empty"})
            continue
        if nm.lower() in known:
            continue
        g = _s(d.get("Gender")).capitalize() or "Other"
        age = _s(d.get("Age"))
        try:
            age = int(float(age)) if age else None
            if age is not None and not 0 <= age <= 120:
                raise ValueError
        except ValueError:
            member_errors.append({"line": n, "error": f"Age '{_s(d.get('Age'))}' is not a number 0-120"})
            continue
        if g not in ("Male", "Female", "Other"):
            member_errors.append({"line": n, "error": f"Gender '{_s(d.get('Gender'))}' must be Male, Female or Other"})
            continue
        from .main import clean_phone                       # same rules as the Family tab
        try:
            phone = clean_phone(_s(d.get("WhatsApp")))
        except Exception:
            member_errors.append({"line": n, "error": f"WhatsApp number '{_s(d.get('WhatsApp'))}' is not valid"})
            continue
        known[nm.lower()] = nm
        new_members.append({"name": nm[:40], "gender": g, "age": age, "role": _s(d.get("Role"))[:30], "phone": phone})
    have = {(r["member_id"], r["title"].strip().lower(), r["session"], r["freq_type"], r["start_date"])
            for r in conn.execute("SELECT member_id, title, session, freq_type, start_date FROM tasks WHERE active=1")}
    id_of = lambda nm: existing.get(nm.lower())
    out, seen = [], set()
    for n, d in tasks:
        row = {"line": n, "member": _s(d.get("Member")), "title": _s(d.get("Task"))}
        try:
            t = parse_row(d, known, today)
            sig = (id_of(t["member"]) if id_of(t["member"]) else ("new", t["member"].lower()), t["title"].lower(), t["session"], t["freq_type"], t["start_date"])
            if sig in have or sig in seen:
                row.update(status="duplicate", message="Already there, will be skipped")
            else:
                seen.add(sig)
                row.update(status="ok", message="", task=t, session=t["session"], time=t["time"], must=bool(t["must_do"]), repeat=FREQUENCIES.get(t["freq_type"], t["freq_type"]).split(" (")[0])
        except Bad as e:
            row.update(status="error", message=str(e))
        out.append(row)
    return {"rows": out, "new_members": new_members, "member_errors": member_errors,
            "counts": {"ok": sum(r["status"] == "ok" for r in out), "error": sum(r["status"] == "error" for r in out),
                       "duplicate": sum(r["status"] == "duplicate" for r in out), "new_members": len(new_members)}}


def commit(conn, filename: str, data: bytes, today: str | None = None) -> dict:
    """Add every good row (and the new people they need). Rows with problems are skipped, never half-added."""
    rep = analyse(conn, filename, data, today)
    ids = {r["name"].lower(): r["id"] for r in conn.execute("SELECT id, name FROM members")}
    for m in rep["new_members"]:
        cur = conn.execute("INSERT INTO members(name, gender, age, role, phone) VALUES (?,?,?,?,?)", (m["name"], m["gender"], m["age"], m["role"], m["phone"]))
        ids[m["name"].lower()] = cur.lastrowid
    added = 0
    for r in rep["rows"]:
        if r["status"] != "ok":
            continue
        t = r["task"]
        conn.execute("""INSERT INTO tasks(member_id,title,session,time,must_do,freq_type,freq_interval,freq_unit,freq_days,start_date,end_date,remind_before)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (ids[t["member"].lower()], t["title"], t["session"], t["time"], t["must_do"], t["freq_type"], t["freq_interval"],
                      t["freq_unit"], t["freq_days"], t["start_date"], t["end_date"], t["remind_before"]))
        added += 1
    return {"added": added, "members_added": len(rep["new_members"]), "skipped_errors": rep["counts"]["error"], "skipped_duplicates": rep["counts"]["duplicate"]}


def template_xlsx() -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    head = PatternFill("solid", fgColor="4F46E5")
    ws = wb.active
    ws.title = "Tasks"
    ws.append(HEAD)
    for i, w in enumerate([14, 34, 11, 8, 10, 16, 16, 7, 9, 12, 12, 12], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
        c = ws.cell(row=1, column=i)
        c.fill, c.font, c.alignment = head, Font(bold=True, color="FFFFFF"), Alignment(horizontal="center")
    ws.freeze_panes = "A2"
    for col, opts in (("C", "Morning,Afternoon,Evening"), ("E", "Yes,No"), ("F", "Daily,Alternate days,Weekly,Every 15 days,Monthly,Quarterly,Once,Custom"), ("I", "days,weeks,months")):
        dv = DataValidation(type="list", formula1=f'"{opts}"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{col}2:{col}1000")
    for r in range(2, 1001):
        ws.cell(row=r, column=4).number_format = "@"
        ws.cell(row=r, column=10).number_format = "dd-mm-yyyy"
        ws.cell(row=r, column=11).number_format = "dd-mm-yyyy"
    m = wb.create_sheet("Members")
    m.append(MEMBER_HEAD)
    for i, w in enumerate([16, 10, 6, 14, 16], 1):
        m.column_dimensions[get_column_letter(i)].width = w
        c = m.cell(row=1, column=i)
        c.fill, c.font = head, Font(bold=True, color="FFFFFF")
    h = wb.create_sheet("Help")
    lines = [
        ("How to fill the Tasks sheet", True),
        ("One row = one task for one person. Do not change the headings in row 1. Empty rows are ignored.", False),
        ("Member: the person's name exactly as in the app (or list new people in the Members sheet).", False),
        ("Task: what to do (up to 120 letters).", False),
        ("Session: Morning, Afternoon or Evening. If you leave it empty but give a Time, it is worked out from the time.", False),
        ("Time: optional, like 07:30 or 7:30 pm.", False),
        ("Must do?: Yes (default) or No (optional task).", False),
        ("Repeat: Daily (default), Alternate days, Weekly, Every 15 days, Monthly, Quarterly, Once, Custom.", False),
        ("Weekdays: for Weekly, like Mon, Wed, Fri. If empty, the weekday of the Start date is used.", False),
        ("Every + Unit: only for Custom, for example Every 3 and Unit days.", False),
        ("Start date: when it first applies, like 01-12-2026 (day-month-year). Empty = today.", False),
        ("End date: optional. Reminder: empty = family default, Off, At time, 10 min, 1 hour.", False),
        ("", False),
        ("Examples (type them in the Tasks sheet)", True),
        ("Rahul | Homework | Evening | 19:00 | Yes | Daily", False),
        ("Priya | Piano class | Afternoon | 17:30 | No | Weekly | Mon, Thu", False),
        ("Dad | Pay electricity bill | Morning | | Yes | Monthly | | | | 05-12-2026", False),
        ("Mom | Clean water filter | Morning | | Yes | Custom | | 2 | weeks | 01-12-2026", False),
        ("", False),
        ("After filling it, open the app > Family tab > Import tasks, choose this file and check the preview before importing.", False),
    ]
    h.column_dimensions["A"].width = 110
    for t, bold in lines:
        h.append([t])
        h.cell(row=h.max_row, column=1).font = Font(bold=bold, size=13 if bold else 11)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
