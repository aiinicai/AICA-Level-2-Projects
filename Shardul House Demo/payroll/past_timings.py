"""
Brings in timings of past months from the office's own working-hours workbook:
blocks with Date, Day, In Time, Out Time and Total Time, one block per employee
and month, on any number of sheets.

Months loaded from the old salary sheet stay locked: only their timings and
shortfall leave are filled in. Salary and leave of those months never change.
"""
import json
import re
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from . import attendance_excel as sheet
from .engine import D
from .service import Problem, month_name

DAY_STYLES = ("%d-%b-%Y", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y", "%d-%b-%y")


def _day(value):
    if isinstance(value, datetime):
        return value.date()
    for style in DAY_STYLES:
        try:
            return datetime.strptime(str(value).strip(), style).date()
        except ValueError:
            pass
    return None


def _text(value):
    return " ".join(str(value).split()) if value is not None else ""


def _times(shown):
    """How many of the two times are given."""
    return sum(any(ch.isdigit() for ch in text) for text in shown)


def _same(shown):
    """Two wordings of a day off, such as Holiday and Rakshabandhan, are not a difference."""
    if any(ch.isdigit() for ch in "".join(shown)):
        return shown
    return "leave" if "leave" in shown[0].lower() else "off"


def _employee(staff, *texts):
    """Finds the employee whose first name appears in the sheet's name or a heading."""
    for text in texts:
        words = re.findall(r"[a-z]+", _text(text).lower())
        found = [e for e in staff if e["name"].split()[0].lower() in words]
        if len(found) == 1:
            return found[0]
    return None


def _blocks(ws):
    """(row of headings, date column, in column) of each block on a sheet."""
    top = [[_text(c.value).lower() for c in line] for line in ws.iter_rows(min_row=1, max_row=12)]
    for r, line in enumerate(top, 1):
        dates = [c for c, v in enumerate(line, 1) if v == "date"]
        for c, v in enumerate(line, 1):
            if v == "in time" and line[c:c + 1] == ["out time"]:
                left = [d for d in dates if d < c]
                if left:
                    yield r, left[-1], c


def _half_days(payroll, names, found, messages):
    """The workbook has no mark for a half day, but the salary record may show one."""
    for (emp, y, m), entries in found.items():
        stored = payroll.db.one("SELECT data FROM results WHERE employee=? AND year=? AND month=?", emp, y, m)
        if not stored:
            continue
        had = json.loads(stored["data"])
        gap = D(had["normal"]) + D(had["discretionary"]) - sum(D(x["leave_days"]) for x in entries.values())
        short = sorted((x["time_out"] - x["time_in"], day) for day, x in entries.items()
                       if None not in (x["time_in"], x["time_out"]) and day.weekday() != 6)
        if gap == D("0.5") and short and short[0][0] <= 5 * 60:
            entries[short[0][1]].update(leave_days="0.5", leave_type="Leave")
            messages.append(f"{names[emp]}, {short[0][1]:%d %b %Y}: taken as the half day shown in the salary record")


def _as_decided(payroll, found):
    """Leave on an office holiday is not leave; days already recorded as discretionary stay so."""
    holidays = {r["day"]: r["name"] for r in payroll.db.rows("SELECT * FROM holidays")}
    for (emp, y, m), entries in found.items():
        stored = payroll.db.one("SELECT data FROM results WHERE employee=? AND year=? AND month=?", emp, y, m)
        special = {d: kind for d, kind, _ in json.loads(stored["data"])["special_days"]} if stored else {}
        for day, x in entries.items():
            if x["leave_days"] != "1":
                continue
            if day.isoformat() in holidays:
                x.update(leave_days="0", leave_type="", discretionary=0, note=holidays[day.isoformat()])
            elif day.isoformat() in special:
                x.update(leave_type=special[day.isoformat()], discretionary=1)


def read(payroll, *paths):
    """Returns ({(employee id, year, month): {day: entry}}, [messages]). Saves nothing."""
    sheets = []
    for path in paths:
        try:
            sheets += [(Path(path).stem, ws) for ws in load_workbook(path, data_only=True).worksheets]
        except Exception:
            raise Problem(f"{Path(path).name} could not be opened. Please choose Excel files (.xlsx).")
    staff = payroll.db.employees()
    names = {e["id"]: e["name"] for e in staff}
    types = {r["name"].lower(): r for r in payroll.db.rows("SELECT * FROM leave_types")}
    found, seen, messages = {}, {}, []
    for file, ws in sheets:
        for r0, dc, ic in _blocks(ws):
            above = [ws.cell(r, c).value for r in range(r0 - 1, 0, -1) for c in (ic, dc)]
            e = _employee(staff, *above, ws.title)
            if e is None:
                messages.append(f"{file}, sheet '{ws.title}': the employee of the column beside row {r0} was not recognised, so it was skipped")
                continue
            for r in range(r0 + 1, ws.max_row + 1):
                day = _day(ws.cell(r, dc).value)
                if day is None:
                    continue
                raw = [ws.cell(r, ic + k).value for k in range(3)]
                at, shown = f"{e['name']}, {day:%d %b %Y}", tuple(_text(v) for v in raw[:2])
                before = seen.get((e["id"], day))
                # a day with both times is always preferred to one with a time missing
                better = before and _times(before) == 1 and _times(shown) == 2
                if before and not better:
                    if _same(before) != _same(shown) and not (_times(before) == 2 and _times(shown) == 1):
                        messages.append(f"{at}: '{' to '.join(before)}' in one place and "
                                        f"'{' to '.join(shown)}' in {file}; the first was used")
                    continue
                seen[e["id"], day] = shown
                x = dict(time_in=None, time_out=None, leave_days="0", leave_type="", discretionary=0, note="")
                word = shown[0].lower()
                if any(ch.isdigit() for ch in shown[0]) or any(ch.isdigit() for ch in shown[1]):
                    for key, value, leaving in (("time_in", raw[0], False), ("time_out", raw[1], True)):
                        try:
                            x[key] = sheet.read_time(value, leaving)
                        except ValueError:
                            pass        # reported below, when no other sheet has it
                    if None not in (x["time_in"], x["time_out"]):
                        if x["time_out"] <= x["time_in"]:
                            messages.append(f"{at}: out time is not after in time; out time left blank")
                            x["time_out"] = None
                        else:
                            total = re.fullmatch(r"(\d+):(\d\d)(:00)?", _text(raw[2]))
                            if total and int(total[1]) * 60 + int(total[2]) != x["time_out"] - x["time_in"]:
                                messages.append(f"{at}: total {_text(raw[2])} does not match its times; the times were used")
                elif word in ("", "-", "sunday"):
                    continue
                elif word in types:
                    kind = types[word]
                    x.update(leave_days="1", leave_type=kind["name"], discretionary=kind["discretionary"])
                elif "leave" in word:
                    x.update(leave_days="1", leave_type="Leave", note=shown[0])
                elif word == "working":
                    x["note"] = "Worked; times not given"
                    messages.append(f"{at}: marked Working without times")
                else:
                    x["note"] = shown[0]        # a holiday or comp off: nothing to count
                found.setdefault((e["id"], day.year, day.month), {})[day] = x
    if not found:
        raise Problem("No timings were found. Each block needs the headings Date, In Time and Out Time in one row.")
    for (emp, y, m), entries in sorted(found.items()):
        for day, x in sorted(entries.items()):
            if (x["time_in"] is None) != (x["time_out"] is None):
                messages.append(f"{names[emp]}, {day:%d %b %Y}: {'in' if x['time_in'] is None else 'out'} time is missing, "
                                "so this day's hours are not counted")
    _as_decided(payroll, found)
    _half_days(payroll, names, found, messages)
    for (emp, y, m), entries in found.items():
        row = payroll.db.employee(emp)
        stored = payroll.db.one("SELECT data FROM results WHERE employee=? AND year=? AND month=?", emp, y, m)
        if stored:
            had = json.loads(stored["data"])
            old, new = D(had["normal"]) + D(had["discretionary"]), sum(D(x["leave_days"]) for x in entries.values())
            if old != new:
                messages.append(f"{names[emp]}, {month_name(y, m)}: {new.normalize():f} leave day(s) here, "
                                f"{old.normalize():f} in the salary record; the salary record is not changed")
        for day in list(entries):
            if not payroll.in_service(row, day):
                messages.append(f"{names[emp]}, {day:%d %b %Y}: outside the working period, so skipped")
                del entries[day]
    return found, list(dict.fromkeys(messages))


def save(payroll, found):
    """Returns the months saved. Everything is checked before anything is written."""
    db = payroll.db
    until = tuple(db.get("loaded_until") or (0, 0))
    later = db.one("SELECT year, month FROM locked WHERE year*12+month > ? ORDER BY year DESC, month DESC", until[0] * 12 + until[1])
    if later and any((y, m) <= (later["year"], later["month"]) for _, y, m in found):
        raise Problem(f"Please reopen {month_name(later['year'], later['month'])} first, because its shortfall leave "
                      "starts from these earlier months.")
    past = {k: v for k, v in found.items() if k[1:] <= until and db.is_locked(*k[1:])}
    missing = [k for k in past if not db.one("SELECT 1 FROM results WHERE employee=? AND year=? AND month=?", *k)]
    with db.con as con:
        for (emp, y, m), entries in past.items():
            if (emp, y, m) in missing:
                continue
            con.execute("DELETE FROM attendance WHERE employee=? AND day LIKE ?", (emp, f"{y:04d}-{m:02d}-%"))
            for day, x in entries.items():
                con.execute("INSERT INTO attendance VALUES(?,?,?,?,?,?,?,?)",
                            (emp, day.isoformat(), x["time_in"], x["time_out"], x["leave_days"], x["leave_type"],
                             x["discretionary"], x["note"]))
            data = json.loads(con.execute("SELECT data FROM results WHERE employee=? AND year=? AND month=?",
                                          (emp, y, m)).fetchone()["data"])
            data["hours"] = payroll.month_hours(emp, y, m)
            con.execute("UPDATE results SET data=? WHERE employee=? AND year=? AND month=?", (json.dumps(data), emp, y, m))
    for (emp, y, m), entries in found.items():
        if (emp, y, m) not in past:
            payroll.save_attendance(emp, y, m, entries)
    months = sorted({k[1:] for k in found})
    db.log("Past timings imported", ", ".join(month_name(*x) for x in months))
    return months
