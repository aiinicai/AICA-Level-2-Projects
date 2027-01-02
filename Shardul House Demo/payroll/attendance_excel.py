"""The Excel sheet for typing the register, and reading it back."""
from datetime import datetime, time, timedelta
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.drawing.image import Image as Picture
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.datetime import to_excel
from openpyxl.worksheet.datavalidation import DataValidation

from .database import to_date
from .service import LONG_AGO, Problem, month_name

MARK = "PAYROLL-ATTENDANCE"
FIRST_ROW = 7
HALF = "Half day"


def read_time(value, leaving):
    """
    Minutes from midnight, or None when blank. The register has no am/pm:
    in times from 1 to 7 and all out times before 12 are taken as pm.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, datetime):     # 10.45 was typed in place of 10:45
        value = f"{round(to_excel(value), 4):g}"
    if isinstance(value, time):
        hour, minute = value.hour, value.minute
    elif isinstance(value, timedelta):
        hour, minute = divmod(int(value.total_seconds()) // 60, 60)
    else:
        text = str(value).strip().lower().replace(" ", "")
        suffix = text[-2:] if text[-2:] in ("am", "pm") else ""
        text = text[:-2] if suffix else text
        parts = text.replace(".", ":").split(":")
        if len(parts) != 2 or not all(p.isdigit() for p in parts) or ("." in text and len(parts[1]) != 2):
            raise ValueError("type the time as 10:45")
        hour, minute = int(parts[0]), int(parts[1])
        if suffix == "pm" and hour < 12:
            hour += 12
        if suffix == "am":
            if hour == 12:
                hour = 0
            if minute > 59 or hour > 23:
                raise ValueError("not a valid time")
            return hour * 60 + minute
    if hour > 23 or minute > 59:
        raise ValueError("not a valid time")
    if hour < (12 if leaving else 8):
        hour += 12
    return hour * 60 + minute


def show_time(minutes):
    if minutes is None:
        return ""
    return f"{(minutes // 60 - 1) % 12 + 1}:{minutes % 60:02d}"


def _as_written(minutes, leaving):
    """6:30 rather than 18:30, as in the register, whenever it will be read back the same."""
    short = time(minutes // 60 - 12 if minutes >= 13 * 60 else minutes // 60, minutes % 60)
    return short if read_time(short, leaving) == minutes else time(minutes // 60, minutes % 60)


def _staff(payroll, year, month):
    return [e for e in payroll.staff(year, month) if e["leave_on"] or e["hours_on"]]


def make_template(payroll, year, month, path, filled=None, doubts=None, pictures=(), notes=()):
    """
    An empty sheet, or one showing what is already saved. After reading a register,
    filled = {name: {day: entry}}, doubts = {name: {day: [reasons]}} and its pictures.
    """
    staff = _staff(payroll, year, month)
    if not staff:
        raise Problem("There are no employees with leave or hours tracking in this month.")
    db = payroll.db
    holidays = {to_date(r["day"]): r["name"] for r in db.rows("SELECT * FROM holidays")}
    types = [r["name"] for r in db.rows("SELECT name FROM leave_types ORDER BY discretionary, name")]
    book = Workbook()
    ws = book.active
    ws.title = "Attendance"
    navy, grey = PatternFill("solid", fgColor="14294B"), PatternFill("solid", fgColor="E8EAEE")
    entry = PatternFill("solid", fgColor="FFFBEA")
    line = Side(style="thin", color="C9CFDA")
    box = Border(left=line, right=line, top=line, bottom=line)
    ws["A1"] = f"Shardul House: attendance for {month_name(year, month)}"
    ws["A1"].font = Font(name="Arial", size=14, bold=True, color="14294B")
    ws["A2"] = ("Type times as 10:45 and 6:30. Choose the leave from the list. Fill only the cream cells. "
                "Example: In 10:45, Out 6:50, Leave blank.")
    ws["A3"] = ("A Sunday or holiday worked: type its times. Half day: type the times and choose Half day. "
                "Otherwise leave Sundays and holidays blank.")
    for cell in ("A2", "A3"):
        ws[cell].font = Font(name="Arial", size=10, color="4A5A75")
    ws["A4"], ws["B4"], ws["C4"] = MARK, year, month
    ws.row_dimensions[4].hidden = True
    head = Font(name="Arial", size=10, bold=True, color="FFFFFF")
    for col, text in ((1, "Date"), (2, "Day")):
        ws.cell(5, col, text)
        ws.cell(5, col).font, ws.cell(5, col).fill = head, navy
        ws.cell(6, col).fill = navy
    pick = DataValidation(type="list", formula1="=Lists!$A$1:$A$%d" % (len(types) + 1), allow_blank=True)
    pick.error, pick.errorTitle = "Please choose from the list.", "Leave"
    ws.add_data_validation(pick)
    lists = book.create_sheet("Lists")
    for i, name in enumerate(types + [HALF], 1):
        lists.cell(i, 1, name)
    lists.sheet_state = "hidden"
    days = payroll.days(year, month)
    for n, e in enumerate(staff):
        c = 3 + 3 * n
        ws.merge_cells(start_row=5, start_column=c, end_row=5, end_column=c + 2)
        ws.cell(5, c, e["name"])
        for k, text in enumerate(("In", "Out", "Leave")):
            ws.cell(6, c + k, text)
            for r in (5, 6):
                ws.cell(r, c + k).font, ws.cell(r, c + k).fill = head, navy
                ws.cell(r, c + k).alignment = Alignment(horizontal="center")
            ws.column_dimensions[get_column_letter(c + k)].width = (8, 8, 15)[k]
        joined, left = to_date(e["joined"]) or LONG_AGO, to_date(e["left_on"])
        have = payroll.entries(e["id"], year, month) if filled is None else filled.get(e["name"], {})
        doubt = (doubts or {}).get(e["name"], {})
        for r, day in enumerate(days, FIRST_ROW):
            outside = day < joined or (left and day > left)
            off = day.weekday() == 6 or day in holidays
            for k in range(3):
                cell = ws.cell(r, c + k)
                cell.border, cell.fill = box, grey if off or outside else entry
                cell.font, cell.alignment = Font(name="Arial", size=10), Alignment(horizontal="center")
                if k < 2:
                    cell.number_format = "h:mm"
            x = have.get(day)
            if x:
                for k, key in enumerate(("time_in", "time_out")):
                    if x[key] is not None:
                        ws.cell(r, c + k, _as_written(x[key], key == "time_out"))
                        ws.cell(r, c + k).number_format = "h:mm"
                if float(x["leave_days"]):
                    ws.cell(r, c + 2, HALF if float(x["leave_days"]) < 1 else x["leave_type"])
            why = doubt.get(day)
            if why:
                for k in range(3):
                    ws.cell(r, c + k).fill = PatternFill("solid", fgColor="F9B872")
                ws.cell(r, c).comment = Comment("Please check: " + "; ".join(why), "Payroll Simplified", 130, 260)
        pick.add(f"{get_column_letter(c + 2)}{FIRST_ROW}:{get_column_letter(c + 2)}{FIRST_ROW + len(days) - 1}")
    for r, day in enumerate(days, FIRST_ROW):
        ws.cell(r, 1, day).number_format = "dd-mmm"
        ws.cell(r, 2, holidays.get(day) or day.strftime("%a"))
        for c in (1, 2):
            ws.cell(r, c).font, ws.cell(r, c).border = Font(name="Arial", size=10), box
            if day.weekday() == 6 or day in holidays:
                ws.cell(r, c).fill = grey
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 10, 14
    ws.freeze_panes = "C7"
    ws.page_setup.orientation, ws.page_setup.fitToHeight = "landscape", 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    if filled is not None:
        ws["A3"] = ("READ FROM THE REGISTER. Please check every entry against the Register sheet. Orange = doubtful; "
                    "point at the In cell to see why." + "".join(f" {n}." for n in notes))
        ws["A3"].font = Font(name="Arial", size=10, bold=True, color="B45309")
    row = 1
    for number_, picture in enumerate(pictures, 1):
        if number_ == 1:
            copy = book.create_sheet("Register")
        small = picture.copy()
        small.thumbnail((1700, 1700))
        data = BytesIO()
        small.save(data, "JPEG", quality=85)
        copy.add_image(Picture(data), f"A{row}")
        row += small.height // 20 + 3
    book.save(path)


def read_sheet(payroll, year, month, path):
    """Returns ({employee id: {day: entry}}, [messages]). Nothing is saved here."""
    try:
        ws = load_workbook(path, data_only=True).worksheets[0]
    except Exception:
        raise Problem("This file could not be opened. Please choose the attendance sheet (.xlsx).")
    if ws["A4"].value != MARK:
        raise Problem("This is not the attendance sheet made by this software. Use 'Make Excel sheet' first.")
    if (ws["B4"].value, ws["C4"].value) != (year, month):
        raise Problem(f"This sheet is for {month_name(ws['B4'].value, ws['C4'].value)}, "
                      f"not {month_name(year, month)}.")
    by_name = {e["name"].strip().lower(): e for e in _staff(payroll, year, month)}
    types = {r["name"].lower(): r for r in payroll.db.rows("SELECT * FROM leave_types")}
    found, messages = {}, []
    for c in range(3, ws.max_column + 1, 3):
        name = str(ws.cell(5, c).value or "").strip()
        if not name:
            continue
        e = by_name.get(name.lower())
        if not e:
            messages.append(f"{name}: no such employee in this month, so this column was skipped")
            continue
        entries = found[e["id"]] = {}
        joined, left = to_date(e["joined"]) or LONG_AGO, to_date(e["left_on"])
        for r, day in enumerate(payroll.days(year, month), FIRST_ROW):
            at = f"{e['name']}, {day:%d %b}"
            x = dict(time_in=None, time_out=None, leave_days="0", leave_type="", discretionary=0, note="")
            for key, col, leaving in (("time_in", c, False), ("time_out", c + 1, True)):
                value = ws.cell(r, col).value
                try:
                    x[key] = read_time(value, leaving)
                except ValueError as error:
                    messages.append(f"{at}: '{value}' not read; {error}")
            text = str(ws.cell(r, c + 2).value or "").strip()
            if text.lower() == HALF.lower():
                x["leave_days"], x["leave_type"] = "0.5", "Leave"
            elif text.lower() in types:
                kind = types[text.lower()]
                x["leave_days"], x["leave_type"], x["discretionary"] = "1", kind["name"], kind["discretionary"]
                if x["time_in"] is not None or x["time_out"] is not None:
                    messages.append(f"{at}: has both times and {kind['name']}; taken as leave")
                    x["time_in"] = x["time_out"] = None
            elif text:
                messages.append(f"{at}: leave '{text}' is not in the list")
            if x["time_in"] is not None and x["time_out"] is not None and x["time_out"] <= x["time_in"]:
                messages.append(f"{at}: out time is not after in time; out time left blank")
                x["time_out"] = None
            if x["time_out"] is not None and x["time_out"] >= 22 * 60:
                messages.append(f"{at}: out time {show_time(x['time_out'])} pm looks late; please check")
            if x["time_in"] is None and x["time_out"] is None and x["leave_days"] == "0":
                continue
            if day < joined or (left and day > left):
                messages.append(f"{at}: outside the working period, so skipped")
                continue
            entries[day] = x
    return found, messages


def save_sheet(payroll, year, month, found):
    for emp, entries in found.items():
        payroll.save_attendance(emp, year, month, entries)
    payroll.db.log("Attendance imported", month_name(year, month))
