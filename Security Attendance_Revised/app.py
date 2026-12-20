"""Security Staff Attendance Management System
ICAI AI Level 2 Capstone Project

Run with:  streamlit run app.py

The whole app is in this one file, and every function does one job:
    1. Settings        2. Data storage     3. Timesheet scanner   4. Calculations
    5. Graphics        6. Downloads        7. Screen helpers      8. Screens
    9. Start the app
"""
import calendar
import html
import re
from datetime import date
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pymupdf
import streamlit as st
from openpyxl.styles import Alignment, Font, PatternFill
from PIL import Image, ImageOps
from sklearn.ensemble import IsolationForest

# =====================================================================
# 1. SETTINGS
# =====================================================================
APP_FOLDER = Path(__file__).resolve().parent
EMPLOYEE_FILE = APP_FOLDER / "employees.csv"
DATA_FILE = APP_FOLDER / "attendance.csv"

EMPLOYEE_COLUMNS = ["Employee ID", "Employee Name", "Project"]
ATTENDANCE_COLUMNS = ["Date", "Employee ID", "Employee Name", "Project", "Status"]

STATUS_OF = {"P": "Present", "A": "Absent", "L": "Leave"}
CODE_OF = {"Present": "P", "Absent": "A", "Leave": "L"}
NEXT_CODE = {"": "P", "P": "A", "A": "L", "L": ""}  # what one click on a calendar day does

COLORS = {"P": "#0f9488", "A": "#dc3c3d", "L": "#f2a600", "": "#e4e8ee"}
TINTS = {"P": "#d3efeb", "A": "#fadcdc", "L": "#fdebc2", "": "#eef1f5"}

MEDIUM_RISK, HIGH_RISK = 10, 20   # absence rate, %
MIN_OCR_CONFIDENCE = 0.5          # marks read below this are flagged for checking
MIN_PEOPLE_FOR_AI = 10            # fewer employees than this is too little for anomaly detection
ALL_PROJECTS = "All projects"


# =====================================================================
# 2. DATA STORAGE
# =====================================================================
def read_table(path, columns):
    """Read a CSV as text, or return an empty table if it does not exist yet."""
    if not path.exists():
        return pd.DataFrame(columns=columns, dtype=str)
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def write_table(table, path):
    """Write a CSV through a temporary file, so a crash cannot leave half a file."""
    temporary = path.with_suffix(".tmp")
    table.to_csv(temporary, index=False)
    temporary.replace(path)


def load_employees():
    """Return all registered employees."""
    return read_table(EMPLOYEE_FILE, EMPLOYEE_COLUMNS)


def load_attendance():
    """Return all saved attendance records."""
    return read_table(DATA_FILE, ATTENDANCE_COLUMNS)


def register_employee(employee_id, name, project):
    """Add one employee. Raises ValueError if a field is empty or the ID is taken."""
    employee_id, name, project = employee_id.strip(), name.strip(), project.strip()
    if not (employee_id and name and project):
        raise ValueError("Please complete all fields.")
    employees = load_employees()
    if employee_id in set(employees["Employee ID"]):
        raise ValueError(f"Employee ID {employee_id} already exists.")
    employees.loc[len(employees)] = [employee_id, name, project]
    write_table(employees, EMPLOYEE_FILE)


def update_employee(employee_id, name, project):
    """Change a name or project. Old attendance keeps the project it was worked on."""
    name, project = name.strip(), project.strip()
    if not (name and project):
        raise ValueError("Please complete all fields.")
    employees = load_employees()
    employees.loc[employees["Employee ID"] == employee_id, ["Employee Name", "Project"]] = [name, project]
    write_table(employees, EMPLOYEE_FILE)

    attendance = load_attendance()
    if not attendance.empty:
        attendance.loc[attendance["Employee ID"] == employee_id, "Employee Name"] = name
        write_table(attendance, DATA_FILE)


def upsert_attendance(records):
    """Add records; a record for the same employee and date replaces the old one.
    Returns (number added, number replaced)."""
    new = pd.DataFrame(records, columns=ATTENDANCE_COLUMNS)
    new = new.drop_duplicates(["Date", "Employee ID"], keep="last")
    old = load_attendance()
    new_keys = new["Date"] + "|" + new["Employee ID"]
    old_keys = old["Date"] + "|" + old["Employee ID"]
    replaced = int(new_keys.isin(old_keys).sum())
    write_table(pd.concat([old[~old_keys.isin(new_keys)], new], ignore_index=True), DATA_FILE)
    return len(new) - replaced, replaced


def load_saved_codes():
    """Return {(employee ID, date text): 'P' / 'A' / 'L'} for everything saved."""
    attendance = load_attendance()
    return {
        (employee, day): CODE_OF[status]
        for employee, day, status in zip(attendance["Employee ID"], attendance["Date"], attendance["Status"])
        if status in CODE_OF
    }


def apply_changes(changes):
    """Save edits given as {(employee ID, date text): code}. A blank code deletes the record."""
    attendance = load_attendance()
    people = load_employees().set_index("Employee ID")
    keys = pd.Series(list(zip(attendance["Employee ID"], attendance["Date"])), index=attendance.index, dtype=object)
    changed = keys.isin(list(changes))
    old_rows = {key: attendance.loc[index] for index, key in keys[changed].items()}

    rows = []
    for (employee, day), code in changes.items():
        if code in STATUS_OF:
            source = old_rows.get((employee, day))
            if source is None:
                source = people.loc[employee]
            rows.append([day, employee, source["Employee Name"], source["Project"], STATUS_OF[code]])
    new = pd.DataFrame(rows, columns=ATTENDANCE_COLUMNS)
    write_table(pd.concat([attendance[~changed], new], ignore_index=True), DATA_FILE)


def get_default_period():
    """Return (year, month) of the newest record, or today's if nothing is saved."""
    dates = pd.to_datetime(load_attendance()["Date"], errors="coerce").dropna()
    newest = dates.max() if len(dates) else date.today()
    return newest.year, newest.month


def list_projects():
    """Return every project name found in employees or attendance."""
    return sorted((set(load_employees()["Project"]) | set(load_attendance()["Project"])) - {""})


def days_in(year, month):
    """Return the number of days in a month."""
    return calendar.monthrange(year, month)[1]


# =====================================================================
# 3. TIMESHEET SCANNER
# Finds the table grid and reads each cell separately, so every mark stays
# with its own day even when the cell next to it is blank or unreadable.
# A PDF that contains real text is read directly, without OCR.
# =====================================================================
@st.cache_resource(show_spinner="Loading the AI reading model (only the first time)...")
def load_ocr_reader():
    """Load EasyOCR once and reuse it."""
    import easyocr
    try:
        return easyocr.Reader(["en"], gpu=False, verbose=False)
    except OSError as error:  # no internet on first use
        raise ValueError("Photos and scans need the AI reading model, which is downloaded once. "
                         "Check the internet connection and try again.") from error


def open_pages(filename, data):
    """Return a list of (grey image, words). Words are empty for photos and scans."""
    if not filename.lower().endswith(".pdf"):
        image = ImageOps.exif_transpose(Image.open(BytesIO(data)))
        return [(np.array(image.convert("L")), [])]

    zoom, pages = 3, []
    with pymupdf.open(stream=data, filetype="pdf") as document:
        for page in document:
            pixels = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY, alpha=False)
            grey = np.frombuffer(pixels.samples, np.uint8).reshape(pixels.h, pixels.stride)[:, :pixels.w].copy()
            words = [
                ((w[0] + w[2]) / 2 * zoom, (w[1] + w[3]) / 2 * zoom, w[4])
                for w in page.get_text("words", sort=True)
            ]
            pages.append((grey, words))
    return pages


def binarize(grey):
    """Return a mask where ink is 255 and paper is 0, even under uneven light."""
    block = max(15, grey.shape[1] // 80 | 1)
    return cv2.adaptiveThreshold(grey, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, block, 10)


def find_table_corners(grey):
    """Return the 4 corners of the largest ruled table on the page."""
    ink = binarize(grey)
    length = max(20, grey.shape[1] // 50)
    across = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, length), np.uint8))
    down = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((max(12, length // 2), 1), np.uint8))
    lines = cv2.dilate(across | down, np.ones((5, 5), np.uint8))
    shapes, _ = cv2.findContours(lines, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not shapes:
        raise ValueError("No table found. Use a clear photo that shows the whole table.")
    points = max(shapes, key=lambda s: cv2.boundingRect(s)[2] * cv2.boundingRect(s)[3]).reshape(-1, 2)
    total, difference = points.sum(axis=1), points[:, 0] - points[:, 1]
    return np.float32([
        points[total.argmin()], points[difference.argmax()],
        points[total.argmax()], points[difference.argmin()],
    ])


def straighten_table(grey, corners):
    """Crop the table and remove tilt. Returns (table image, transform matrix)."""
    top_left, top_right, bottom_right, bottom_left = corners
    width = max(np.linalg.norm(top_right - top_left), np.linalg.norm(bottom_right - bottom_left))
    height = max(np.linalg.norm(bottom_left - top_left), np.linalg.norm(bottom_right - top_right))
    if width < 200 or height < 20:
        raise ValueError("The table is too small to read. Use a closer or sharper photo.")
    scale, margin = max(1.0, 2600 / width), 6
    width, height = int(width * scale), int(height * scale)
    target = np.float32([[0, 0], [width, 0], [width, height], [0, height]]) + margin
    matrix = cv2.getPerspectiveTransform(corners, target)
    size = (width + 2 * margin, height + 2 * margin)
    table = cv2.warpPerspective(grey, matrix, size, flags=cv2.INTER_CUBIC, borderValue=255)
    return table, matrix


def find_line_positions(line_mask, axis, coverage):
    """Return the centre of every line that covers enough of the table."""
    strength = (line_mask > 0).mean(axis=axis)
    groups = []
    for position in np.flatnonzero(strength > coverage):
        if groups and position - groups[-1][-1] <= 6:
            groups[-1].append(position)
        else:
            groups.append([position])
    return [int(np.mean(group)) for group in groups]


def find_grid(table):
    """Return (row line positions, column line positions)."""
    ink = binarize(table)
    across = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, table.shape[1] // 40), np.uint8))
    rows = find_line_positions(cv2.dilate(across, np.ones((7, 1), np.uint8)), axis=1, coverage=0.5)
    if len(rows) < 3:
        raise ValueError("Table rows not found. Use a sharper, flatter photo.")

    # Longer than any letter, so the stem of a "P" is never taken for a column line
    row_height = int(np.median(np.diff(rows)))
    down = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((max(12, int(row_height * 0.85)), 1), np.uint8))
    columns = find_line_positions(cv2.dilate(down, np.ones((1, 7), np.uint8)), axis=0, coverage=0.5)
    if len(columns) < 10:
        raise ValueError("Table columns not found. Use a sharper, flatter photo.")
    return rows, columns


def read_cells_from_text(words, matrix, rows, columns):
    """Put every PDF word into its grid cell. Returns a list of rows of text."""
    cells = [["" for _ in columns[1:]] for _ in rows[1:]]
    for x, y, text in words:
        x, y = cv2.perspectiveTransform(np.float32([[[x, y]]]), matrix)[0, 0]
        row, column = np.searchsorted(rows, y) - 1, np.searchsorted(columns, x) - 1
        if 0 <= row < len(cells) and 0 <= column < len(cells[0]):
            cells[row][column] = f"{cells[row][column]} {text}".strip()
    return cells


def extract_writing(cell):
    """Return only the writing in a cell, without grid lines, or None if it is blank."""
    height, width = cell.shape
    _, ink = cv2.threshold(cell, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    if np.percentile(cell, 95) - np.percentile(cell, 1) < 40:
        return None  # nothing but paper
    count, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    keep = np.zeros_like(ink)
    for index in range(1, count):
        x, y, w, h, area = stats[index]
        on_edge = x <= 1 or y <= 1 or x + w >= width - 1 or y + h >= height - 1
        upright = h > height * 0.7 and w < height * 0.15
        flat = w > width * 0.3 and h < height * 0.15
        is_line = on_edge and (upright or flat)
        if not is_line and area >= height * height * 0.003:
            keep[labels == index] = 255
    ys, xs = np.nonzero(keep)
    if len(ys) == 0 or ys.max() - ys.min() < height * 0.2:
        return None
    clean = np.where(cv2.dilate(keep, np.ones((3, 3), np.uint8)) > 0, cell, 255).astype(np.uint8)
    return clean[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def recognise(snippets, allowed=None):
    """OCR many snippets in one go. Returns [(text, confidence)]; None gives ('', 1)."""
    results = [("", 1.0)] * len(snippets)
    tiles, boxes, owners, left = [], [], [], 0
    for index, snippet in enumerate(snippets):
        if snippet is None:
            continue
        scale = 44 / snippet.shape[0]
        resized = cv2.resize(snippet, (max(8, int(snippet.shape[1] * scale)), 44), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
        tile = cv2.copyMakeBorder(resized, 10, 10, 16, 16, cv2.BORDER_CONSTANT, value=255)
        tiles.append(tile)
        boxes.append([left, left + tile.shape[1], 0, 64])
        owners.append(index)
        left += tile.shape[1]
    if tiles:
        found = load_ocr_reader().recognize(np.hstack(tiles), horizontal_list=boxes, free_list=[], allowlist=allowed, detail=1, batch_size=16)
        owner_at = {box[0]: owner for box, owner in zip(boxes, owners)}
        for box, text, confidence in found:
            results[owner_at[int(box[0][0])]] = (text.strip(), float(confidence))
    return results


def find_first_day_column(top_rows):
    """Days start right after the Project column, whatever the length of the month."""
    for row in top_rows:
        for index, text in enumerate(row):
            if re.search(r"pro.{0,2}ec|project", text, re.I):
                return index + 1
    return 4  # SNO, Employee, Employee Name, Project


def read_top_rows(table, rows, columns):
    """OCR the first cells of the first rows, enough to find the Project column."""
    return [
        [text for text, _ in recognise([
            extract_writing(table[top + 5:bottom - 5, left + 5:right - 5]) for left, right in zip(columns[:7], columns[1:8])])]
        for top, bottom in zip(rows[:3], rows[1:4])
    ]


def read_cells_with_ocr(table, rows, columns, first_day_column):
    """OCR the table cell by cell. Returns (rows of text, rows of confidence)."""
    texts, confidences = [], []
    inset = 5
    for top, bottom in zip(rows, rows[1:]):
        snippets = [
            extract_writing(table[top + inset:bottom - inset, left + inset:right - inset])
            for left, right in zip(columns, columns[1:])
        ]
        found = recognise(snippets[:first_day_column]) + recognise(snippets[first_day_column:], allowed="PALpal")
        texts.append([text for text, _ in found])
        confidences.append([confidence for _, confidence in found])
    return texts, confidences


def clean_employee_id(text):
    """Return an ID such as EMP001, fixing look-alikes such as O/0, I/1 and S/5, or None."""
    match = re.search(r"E\s*M\s*P\s*([0-9OQIL|SBZ\s]{1,8})(?![A-Za-z])", text, re.I)
    if not match or "employee" in text.lower():
        return None
    digits = re.sub(r"\s", "", match.group(1)).upper().translate(str.maketrans("OQIL|SBZ", "00111582"))
    return f"EMP{digits}" if digits else None


def parse_cells(texts, confidences, first_day_column):
    """Return one dict per employee: id, name, project, marks {day: code}, check [days].
    A row with marks but an unreadable ID is kept, so it can be corrected by hand."""
    id_columns = [i for row in texts for i, t in enumerate(row[:first_day_column]) if clean_employee_id(t)]
    if not id_columns:
        return []
    id_column = max(set(id_columns), key=id_columns.count)

    sheet = []
    for row_text, row_confidence in zip(texts, confidences):
        is_heading = "name" in " ".join(row_text[:first_day_column]).lower() and not clean_employee_id(row_text[id_column])
        if is_heading or not any(t.strip().upper() in STATUS_OF for t in row_text[first_day_column:]):
            continue
        details = row_text[id_column + 1:first_day_column] + ["", ""]
        project = re.sub(r"^.*?(?=project)", "", details[1], flags=re.I).strip()
        marks, check = {}, []
        for day, (text, confidence) in enumerate(zip(row_text[first_day_column:], row_confidence[first_day_column:]), start=1):
            if day > 31:
                break
            code = text.strip().upper()[:1]
            if code in STATUS_OF:
                marks[day] = code
            if text and (len(text.strip()) != 1 or code not in STATUS_OF or confidence < MIN_OCR_CONFIDENCE):
                check.append(day)
        sheet.append({
            "id": clean_employee_id(row_text[id_column]) or row_text[id_column].strip(), "name": details[0].strip(" |[]"),
            "project": project, "marks": marks, "check": check,
        })
    return sheet


def find_period(text):
    """Find a month such as 'DEC-26' or 'December 2026'. Returns (year, month) or None."""
    months = "|".join(calendar.month_abbr[1:])
    match = re.search(rf"\b({months})[a-z]*[\s\-/.,']*(20\d\d|\d\d)\b", text, re.I)
    if not match:
        return None
    year = int(match.group(2))
    month = [m.lower() for m in calendar.month_abbr].index(match.group(1).lower())
    return (year if year > 99 else 2000 + year), month


def read_title(grey, words, corners):
    """Return the text above the table, where the month is written."""
    if words:
        top = corners[:, 1].min()
        return " ".join([t for _, y, t in words if y < top] or [t for _, _, t in words])
    above = grey[:max(0, int(corners[:, 1].min()) - 2)]
    if above.shape[0] < 15:
        return ""
    return " ".join(load_ocr_reader().readtext(above, detail=0))


def scan_page(grey, words):
    """Read one page. Returns {'rows', 'period', 'image'}."""
    corners = find_table_corners(grey)
    table, matrix = straighten_table(grey, corners)
    rows, columns = find_grid(table)

    sheet = []
    if words:
        texts = read_cells_from_text(words, matrix, rows, columns)
        sheet = parse_cells(texts, np.ones((len(rows), len(columns))), find_first_day_column(texts))
    if not sheet:
        words = []
        first_day_column = find_first_day_column(read_top_rows(table, rows, columns))
        sheet = parse_cells(*read_cells_with_ocr(table, rows, columns, first_day_column), first_day_column)
    return {"rows": sheet, "period": find_period(read_title(grey, words, corners)), "image": table}


def scan_file(filename, data):
    """Scan every page. Returns (pages that were read, list of problems)."""
    scans, problems = [], []
    for number, (grey, words) in enumerate(open_pages(filename, data), start=1):
        try:
            scan = scan_page(grey, words)
            if scan["rows"]:
                scans.append(scan)
            else:
                problems.append(f"Page {number}: no employee numbers like EMP001 found.")
        except ValueError as error:
            problems.append(f"Page {number}: {error}")
    return scans, problems


def clean_project(text):
    """Repair common misreadings of the word Project, such as 'Prolect B'."""
    return re.sub(r"\bpro.{1,2}ect\b", "Project", text, flags=re.I)


def scan_to_table(sheet):
    """Turn scanned rows into an editable table: ID, name, project, then days 1-31."""
    return pd.DataFrame([
        {"Employee ID": row["id"], "Employee Name": row["name"], "Project": clean_project(row["project"]),
         **{str(day): row["marks"].get(day, "") for day in range(1, 32)}}
        for row in sheet
    ])


def table_to_sheet(table):
    """Turn the corrected table back into rows with marks. Empty lines are dropped."""
    table = table.fillna("").astype(str)
    sheet = []
    for _, row in table.iterrows():
        marks = {day: row[str(day)].strip().upper() for day in range(1, 32)}
        marks = {day: code for day, code in marks.items() if code in STATUS_OF}
        if row["Employee ID"].strip() or marks:
            sheet.append({"id": row["Employee ID"].strip(), "name": row["Employee Name"].strip(),
                          "project": row["Project"].strip(), "marks": marks})
    return sheet


def check_sheet(sheet):
    """Raise ValueError if the scanned sheet cannot be saved yet."""
    ids = [row["id"] for row in sheet]
    repeated = sorted({i for i in ids if i and ids.count(i) > 1})
    if repeated:
        raise ValueError(f"The same Employee ID appears twice: {', '.join(repeated)}. Correct it before saving.")
    known = set(load_employees()["Employee ID"])
    incomplete = [row["id"] or "(no ID)" for row in sheet
                  if not row["id"] or (row["id"] not in known and not (row["name"] and row["project"]))]
    if incomplete:
        raise ValueError(f"Fill in the ID, name and project for: {', '.join(incomplete)}")


def find_overwrites(sheet, year, month):
    """Count saved marks that are different from the scanned ones and would be replaced."""
    saved = load_saved_codes()
    return sum(
        saved.get((row["id"], f"{year}-{month:02d}-{day:02d}"), code) != code
        for row in sheet for day, code in row["marks"].items()
    )


def save_scanned_sheet(sheet, year, month):
    """Register unknown employees, then save all marks. Returns a summary sentence."""
    check_sheet(sheet)
    last_day = days_in(year, month)
    if not any(day <= last_day for row in sheet for day in row["marks"]):
        raise ValueError("There are no marks to save.")

    known = set(load_employees()["Employee ID"])
    new_people = [row for row in sheet if row["id"] not in known]
    for row in new_people:
        register_employee(row["id"], row["name"], row["project"])

    people = load_employees().set_index("Employee ID")
    records = [
        [str(date(year, month, day)), row["id"], people.loc[row["id"], "Employee Name"],
         people.loc[row["id"], "Project"], STATUS_OF[code]]
        for row in sheet for day, code in row["marks"].items() if day <= last_day
    ]
    added, replaced = upsert_attendance(records)
    return (f"Saved {calendar.month_name[month]} {year}: {added} days added, {replaced} replaced, "
            f"{len(new_people)} new employees registered.")


def list_scan_notes(sheet, checks, year, month):
    """Return the things a person should look at before saving a scan."""
    people = load_employees().set_index("Employee ID")
    last_day, notes = days_in(year, month), []
    for row in sheet:
        if not re.fullmatch(r"EMP\d+", row["id"]):
            notes.append(f"'{row['id']}' does not look like an employee ID such as EMP001.")
        elif row["id"] not in people.index:
            notes.append(f"{row['id']} is new and will be registered as '{row['name']}' on '{row['project']}'. Check the spelling.")
        elif row["project"] and row["project"] != people.loc[row["id"], "Project"]:
            notes.append(f"{row['id']} is registered on '{people.loc[row['id'], 'Project']}', but the sheet says "
                         f"'{row['project']}'. The registered project is used.")
        blank = [day for day in range(1, last_day + 1) if day not in row["marks"]]
        unsure = [day for day in checks.get(row["id"], []) if day <= last_day and day not in blank]
        if blank:
            notes.append(f"{row['id']}: no mark for day {', '.join(map(str, blank))}.")
        if unsure:
            notes.append(f"{row['id']}: hard to read, please check day {', '.join(map(str, unsure))}.")
    today = date.today()
    if any(date(year, month, day) > today for row in sheet for day in row["marks"] if day <= last_day):
        notes.append(f"This sheet has marks for dates after today ({today:%d %B %Y}).")
    return notes


# =====================================================================
# 4. CALCULATIONS
# =====================================================================
def select_month(attendance, year, month, project=ALL_PROJECTS):
    """Return that month's valid records, with Day and Code columns added."""
    rows = attendance[
        attendance["Date"].str.startswith(f"{year}-{month:02d}-") & attendance["Status"].isin(list(CODE_OF))
    ]
    if project != ALL_PROJECTS:
        rows = rows[rows["Project"] == project]
    rows = rows.drop_duplicates(["Date", "Employee ID"], keep="last").copy()
    rows["Day"] = rows["Date"].str[-2:].astype(int)
    rows["Code"] = rows["Status"].map(CODE_OF)
    return rows


def add_totals(table):
    """Add Present / Absent / Leave totals to a table that has one column per day."""
    marks = table[day_columns(table)]
    return table.assign(**{status: (marks == code).sum(axis=1) for status, code in CODE_OF.items()})


def day_columns(table):
    """Return the names of the day columns ('1', '2', ...)."""
    return [column for column in table.columns if column.isdigit()]


def build_monthly_table(year, month, project=ALL_PROJECTS):
    """Return one row per employee: a column per day, then Present / Absent / Leave totals."""
    rows = select_month(load_attendance(), year, month, project)
    employees = load_employees()
    if project != ALL_PROJECTS:
        employees = employees[employees["Project"] == project]
    people = pd.concat([employees, rows])[["Employee ID", "Employee Name"]]
    table = people.drop_duplicates("Employee ID").sort_values("Employee ID").reset_index(drop=True)

    code_at = dict(zip(zip(rows["Employee ID"], rows["Day"]), rows["Code"]))
    days = range(1, days_in(year, month) + 1)
    marks = pd.DataFrame(
        [[code_at.get((employee, day), "") for day in days] for employee in table["Employee ID"]],
        columns=[str(day) for day in days], index=table.index, dtype=object,
    )
    return add_totals(pd.concat([table, marks], axis=1))


def count_marks(table):
    """Return {'P': n, 'A': n, 'L': n} for a monthly table."""
    return {code: int(table[status].sum()) for status, code in CODE_OF.items()}


def analyse_risk(year, month, project=ALL_PROJECTS):
    """Return absence rate, risk level and anomaly flag for every employee with records."""
    table = build_monthly_table(year, month, project)[["Employee ID", "Employee Name", *CODE_OF]]
    table["Recorded Days"] = table[list(CODE_OF)].sum(axis=1)
    table = table[table["Recorded Days"] > 0].reset_index(drop=True)
    rate = table["Absent"] / table["Recorded Days"] * 100
    table["Absence Rate (%)"] = rate.round(1)
    table["Risk Level"] = np.select([rate >= HIGH_RISK, rate >= MEDIUM_RISK], ["High", "Medium"], "Low")
    table["AI Anomaly"] = find_anomalies(table)
    return table.sort_values("Absence Rate (%)", ascending=False, ignore_index=True)


def find_anomalies(table):
    """Mark employees whose attendance looks different from everyone else's."""
    if len(table) < MIN_PEOPLE_FOR_AI:
        return f"Needs {MIN_PEOPLE_FOR_AI}+ employees"
    features = table[["Present", "Absent", "Leave", "Absence Rate (%)"]]
    flags = IsolationForest(contamination=0.1, random_state=42).fit_predict(features)
    return np.where(flags == -1, "Unusual Pattern", "Normal Pattern")

# =====================================================================
# 5. GRAPHICS
# Each function returns a piece of HTML. The app and the downloaded
# report use the same pieces, so they always look the same.
# =====================================================================
def get_report_css():
    """Return the style sheet for the graphics, used in the app and in the HTML report."""
    return """<style>
.att{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#17212e;font-size:14px;line-height:1.45}
.att *{box-sizing:border-box}
.att .banner{display:flex;flex-wrap:wrap;gap:8px 24px;align-items:center;justify-content:space-between;
  background:#12263f;color:#fff;border-radius:14px;padding:20px 26px;margin-bottom:14px}
.att .banner b{font-size:25px;font-weight:650;display:block;line-height:1.25}.att .banner span{color:#b9c8da}
.att .banner .rate{text-align:right}.att .banner .rate b{font-size:32px}
.att .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:14px;margin-bottom:14px}
.att .card{background:#fff;border:1px solid #dfe5ec;border-radius:14px;padding:18px 20px;margin-bottom:14px}
.att .cards .card{margin:0;padding:14px 18px}
.att .card h3{font-size:16px;font-weight:650;margin:0 0 12px;padding:0;color:#17212e}
.att .label{color:#5b6877;font-size:13px;display:flex;align-items:center;gap:7px}
.att .label i,.att .legend i{width:11px;height:11px;border-radius:3px;display:inline-block;flex:none}
.att .value{font-size:30px;font-weight:650;line-height:1.25}
.att .split{display:grid;grid-template-columns:minmax(230px,1fr) minmax(0,3fr);gap:14px}
.att .split .card{margin-bottom:14px}
.att .legend{display:flex;flex-wrap:wrap;gap:6px 16px;color:#5b6877;font-size:13px;margin-top:12px}
.att .legend span{display:flex;align-items:center;gap:6px}
.att [data-tip]{position:relative}
.att [data-tip]:hover::after{content:attr(data-tip);position:absolute;left:50%;bottom:calc(100% + 6px);transform:translateX(-50%);
  background:#12263f;color:#fff;font-size:12.5px;font-weight:500;line-height:1.35;padding:6px 10px;border-radius:7px;white-space:nowrap;z-index:20;pointer-events:none}
.att [data-tip].tip-right:hover::after{left:0;transform:none}.att [data-tip].tip-left:hover::after{left:auto;right:0;transform:none}
.att .ring{width:176px;height:176px;border-radius:50%;margin:6px auto 20px;display:grid;place-items:center}
.att .ring>div{width:130px;height:130px;border-radius:50%;background:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center}
.att .ring b{font-size:32px;font-weight:650;line-height:1.1}.att .ring span{color:#5b6877;font-size:13px}
.att .plot{position:relative;height:190px;margin:8px 0 26px 30px;border-bottom:1px solid #bcc5cf}
.att .grid{position:absolute;left:0;right:0;border-top:1px solid #e7ebf0}
.att .grid span{position:absolute;right:calc(100% + 8px);top:-9px;font-size:12px;color:#5b6877}
.att .columns{position:absolute;inset:0;display:flex}
.att .column{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:2px;height:100%}
.att .column:hover{background:#12263f0d}
.att .column div{width:66%;max-width:24px;border-radius:2px}.att .column div:first-child{border-radius:4px 4px 0 0}
.att .column small{position:absolute;top:calc(100% + 5px);font-size:11.5px;color:#5b6877}
.att .bar-row{display:grid;grid-template-columns:minmax(110px,210px) 1fr 108px;gap:14px;align-items:center;padding:6px 0}
.att .bar-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.att .bar-name small{color:#5b6877;font-size:12.5px}
.att .bar{display:flex;gap:2px;height:16px}.att .bar div{border-radius:3px;min-width:3px}
.att .bar-value{text-align:right;font-weight:600;font-variant-numeric:tabular-nums}
.att .scroll{overflow:auto;max-height:560px}
.att table{border-collapse:separate;border-spacing:2px;font-size:13px;margin:0;color:#17212e}
.att th{background:#fff;color:#5b6877;font-weight:600;padding:3px 5px;text-align:center;white-space:nowrap;border:0}
.att th small{display:block;font-weight:400;font-size:11px}.att th.weekend{color:#17212e;background:#eef1f5;border-radius:5px}
.att td{padding:3px 4px;text-align:center;white-space:nowrap;border:0}
.att .left{text-align:left;position:sticky;left:0;background:#fff;z-index:2}
.att .heat{width:100%;border-spacing:1px 2px}.att .heat td.mark{min-width:20px;height:30px;padding:0;border-radius:5px;font-weight:650}
.att .heat td.changed{outline:2px solid #12263f;outline-offset:-2px}
.att .list{width:100%;border-spacing:0}.att .list td,.att .list th{text-align:left;padding:8px 12px;border-bottom:1px solid #e7ebf0}
.att .list th{position:sticky;top:0}
.att .pill{display:inline-block;border-radius:20px;padding:1px 11px;font-weight:600;font-size:12.5px}
.att .empty{color:#5b6877;text-align:center;padding:36px 12px}
.att .foot{color:#5b6877;font-size:13px}
@media(max-width:800px){.att .split{grid-template-columns:1fr;gap:0}.att .bar-row{grid-template-columns:100px 1fr 84px;gap:8px}
  .att .column small{font-size:9px}}
@media print{.att,.att *{-webkit-print-color-adjust:exact;print-color-adjust:exact}.att .card{break-inside:avoid}.att .scroll{overflow:visible;max-height:none}
  .att .heat td.mark{min-width:0;height:22px}.att td,.att th{padding:2px 3px;font-size:10px}@page{size:A4 landscape;margin:10mm}}
</style>"""


def esc(value):
    """Escape text that came from a user or a scan."""
    return html.escape(str(value), quote=True)


def banner_html(title, subtitle, counts=None):
    """Return the dark heading, with the attendance rate on the right when counts are given."""
    total = sum(counts.values()) if counts else 0
    rate = f'<div class="rate"><b>{counts["P"] / total:.0%}</b><span>attendance</span></div>' if total else ""
    return f'<div class="banner"><div><b>{esc(title)}</b><span>{esc(subtitle)}</span></div>{rate}</div>'


def cards_html(items):
    """Return a row of number cards from [(label, value, colour or None)]."""
    cards = ""
    for label, value, color in items:
        key = f'<i style="background:{color}"></i>' if color else ""
        cards += f'<div class="card"><div class="label">{key}{esc(label)}</div><div class="value">{esc(value)}</div></div>'
    return f'<div class="cards">{cards}</div>'


def count_cards_html(table):
    """Return the Employees / Present / Absent / Leave cards for a monthly table."""
    counts = count_marks(table)
    return cards_html([("Employees", len(table), None)] + [
        (f"{STATUS_OF[code]} days", f"{counts[code]:,}", COLORS[code]) for code in "PAL"])


def legend_html():
    """Return the Present / Absent / Leave legend."""
    items = "".join(f'<span><i style="background:{COLORS[c]}"></i>{STATUS_OF[c]} ({c})</span>' for c in "PAL")
    return f'<div class="legend">{items}</div>'


def ring_html(counts):
    """Return a ring chart of {'P': n, 'A': n, 'L': n} with the attendance rate inside."""
    total, start, slices = sum(counts.values()), 0, []
    gap = 0.7 if sum(1 for n in counts.values() if n) > 1 else 0  # white space between slices, in %
    for code in "PAL":
        end = start + counts[code] / total * 100
        if counts[code]:
            slices.append(f"{COLORS[code]} {start:.2f}% {max(start, end - gap):.2f}%, #fff {max(start, end - gap):.2f}% {end:.2f}%")
        start = end
    tip = ", ".join(f"{counts[c]} {STATUS_OF[c].lower()}" for c in "PAL")
    return (f'<div class="ring" data-tip="{tip}" style="background:conic-gradient({", ".join(slices)})">'
            f'<div><b>{counts["P"] / total:.0%}</b><span>present</span></div></div>')


def daily_chart_html(table):
    """Return stacked columns: how many guards were present, absent or on leave each day."""
    days = day_columns(table)
    counts = {code: (table[days] == code).sum() for code in "PAL"}
    most = max(1, int(sum(counts.values()).max()))
    grid = "".join(f'<div class="grid" style="bottom:{value / most * 100:.1f}%"><span>{value}</span></div>'
                   for value in sorted({0, most // 2, most}))
    columns = ""
    for index, day in enumerate(days):
        parts = "".join(f'<div style="height:{counts[c][day] / most * 100:.2f}%;background:{COLORS[c]}"></div>'
                        for c in "LAP" if counts[c][day])
        tip = f"Day {day}: " + ", ".join(f"{counts[c][day]} {STATUS_OF[c].lower()}" for c in "PAL")
        columns += f'<div class="column {tip_side(index, len(days))}" data-tip="{tip}">{parts}<small>{day}</small></div>'
    return f'<div class="plot">{grid}<div class="columns">{columns}</div></div>'


def tip_side(index, count):
    """Keep tooltips near the edges inside the page."""
    return "tip-right" if index < 4 else "tip-left" if index >= count - 4 else ""


def name_html(person):
    """Return an employee's name with the ID in small text."""
    return f'{esc(person["Employee Name"])} <small>{esc(person["Employee ID"])}</small>'


def employee_bars_html(table):
    """Return one Present / Absent / Leave bar per employee with the attendance rate."""
    rows = ""
    for _, person in table.iterrows():
        counts = {code: int(person[STATUS_OF[code]]) for code in "PAL"}
        total = sum(counts.values())
        bar = "".join(
            f'<div style="flex:{n};background:{COLORS[code]}" data-tip="{STATUS_OF[code]}: {n} days"></div>'
            for code, n in counts.items() if n
        ) or f'<div style="flex:1;background:{COLORS[""]}" data-tip="No records"></div>'
        rate = f"{counts['P'] / total:.0%}" if total else "–"
        rows += (f'<div class="bar-row"><div class="bar-name">{name_html(person)}</div>'
                 f'<div class="bar">{bar}</div><div class="bar-value">{rate}</div></div>')
    return rows


def heatmap_html(table, year, month, changed=frozenset()):
    """Return the employee x day grid, coloured by mark. `changed` holds (employee ID, date text) to outline."""
    days = day_columns(table)
    heads = ""
    for day in days:
        weekday = calendar.weekday(year, month, int(day))
        heads += f'<th{" class=weekend" if weekday >= 5 else ""}>{day}<small>{calendar.day_abbr[weekday][:2]}</small></th>'
    body = ""
    for _, person in table.iterrows():
        cells = "".join(mark_cell_html(person, day, f"{year}-{month:02d}-{int(day):02d}", changed) for day in days)
        totals = "".join(f"<td><b>{int(person[status])}</b></td>" for status in CODE_OF)
        body += f'<tr><td class="left">{name_html(person)}</td>{cells}{totals}</tr>'
    return (f'<div class="scroll"><table class="heat"><tr><th class="left">Employee</th>{heads}'
            f'<th>P</th><th>A</th><th>L</th></tr>{body}</table></div>')


def mark_cell_html(person, day, day_text, changed):
    """Return one coloured day cell. Absences and leave are strong colours, so they stand out."""
    code = person[day] if person[day] in STATUS_OF else ""
    look = {"P": (TINTS["P"], "#0a5d55"), "A": (COLORS["A"], "#fff"), "L": (COLORS["L"], "#17212e"), "": (TINTS[""], "#8792a0")}
    background, ink = look[code]
    mark = " changed" if (person["Employee ID"], day_text) in changed else ""
    return (f'<td class="mark{mark}" style="background:{background};color:{ink}" '
            f'title="{esc(person["Employee Name"])}, {day_text}: {STATUS_OF.get(code, "No record")}">{code or "·"}</td>')


def pill_html(text, code):
    """Return a small coloured label."""
    return f'<span class="pill" style="background:{TINTS[code]}">{esc(text)}</span>'


def table_html(table):
    """Return a data table; risk levels and statuses become coloured labels."""
    tint = {"Present": "P", "Absent": "A", "Leave": "L", "No record": "", "Low": "P", "Medium": "L", "High": "A"}
    heads = "".join(f"<th>{esc(column)}</th>" for column in table.columns)
    body = ""
    for row in table.itertuples(index=False):
        body += "<tr>" + "".join(f"<td>{pill_html(v, tint[v]) if v in tint else esc(v)}</td>" for v in row) + "</tr>"
    return f'<div class="scroll"><table class="list"><tr>{heads}</tr>{body}</table></div>'


def risk_bars_html(risk):
    """Return one absence-rate bar per employee, coloured by risk level."""
    color = {"Low": COLORS["P"], "Medium": COLORS["L"], "High": COLORS["A"]}
    rows = ""
    for _, person in risk.iterrows():
        rate, level = person["Absence Rate (%)"], person["Risk Level"]
        tip = f"{person['Absent']} absent of {person['Recorded Days']} recorded days"
        rows += (f'<div class="bar-row"><div class="bar-name">{name_html(person)}</div>'
                 f'<div class="bar" style="background:{COLORS[""]};border-radius:3px" data-tip="{tip}">'
                 f'<div style="width:{rate}%;min-width:0;background:{color[level]}"></div></div>'
                 f'<div class="bar-value">{rate:.0f}% · {level}</div></div>')
    return rows


def card_html(title, content):
    """Return a white card with a heading."""
    return f'<div class="card"><h3>{esc(title)}</h3>{content}</div>'


def overview_html(table):
    """Return the number cards, the ring and the daily chart for one month."""
    return (f'{count_cards_html(table)}<div class="split">'
            f'{card_html("Attendance rate", ring_html(count_marks(table)) + legend_html())}'
            f'{card_html("Guards per day", daily_chart_html(table) + legend_html())}</div>')


def employee_month_html(table, year, month):
    """Return the report for one employee: totals, rate ring, heatmap row and a dated list."""
    person, counts = table.iloc[0], count_marks(table)
    cards = cards_html([(f"{STATUS_OF[c]} days", counts[c], COLORS[c]) for c in "PAL"])
    days = pd.DataFrame([
        {"Date": f"{date(year, month, int(d)):%d %b %Y}",
         "Day": calendar.day_name[calendar.weekday(year, month, int(d))],
         "Status": STATUS_OF.get(person[d], "No record")}
        for d in day_columns(table)])
    return (cards + '<div class="split">'
            + card_html("Attendance rate", ring_html(counts) + legend_html())
            + card_html("Day-by-day record", heatmap_html(table, year, month) + legend_html())
            + '</div>' + card_html("Daily list", table_html(days)))


def monthly_view_html(year, month, project=ALL_PROJECTS, employee=None):
    """Return the complete graphical report for one month, optionally for one employee."""
    table = build_monthly_table(year, month, project)
    subtitle = project
    if employee:
        table = table[table["Employee ID"] == employee].reset_index(drop=True)
        if len(table):
            subtitle = f'{table.loc[0, "Employee Name"]} · {employee} · {project}'
    counts = count_marks(table)
    title = banner_html(f"{calendar.month_name[month]} {year}", subtitle, counts)
    if not sum(counts.values()):
        return f'{title}<div class="card empty">No attendance saved for this month.</div>'
    if employee:
        return title + employee_month_html(table, year, month)
    return (title + overview_html(table)
            + card_html("By employee", employee_bars_html(table) + legend_html())
            + card_html("Day-by-day record", heatmap_html(table, year, month) + legend_html()))

# =====================================================================
# 6. DOWNLOADS
# =====================================================================
def report_page_html(year, month, project=ALL_PROJECTS, employee=None):
    """Return a standalone web page that opens in any browser, works offline and prints cleanly."""
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Attendance {calendar.month_name[month]} {year}</title>{get_report_css()}</head>'
            f'<body style="background:#f2f5f8;margin:0;padding:20px"><div class="att" style="max-width:1280px;margin:auto">'
            f'{monthly_view_html(year, month, project, employee)}<div class="foot">Security Staff Attendance · created {date.today():%d %B %Y}</div>'
            f'</div></body></html>')


def to_excel(table):
    """Return the monthly table as a coloured Excel file."""
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        table.to_excel(writer, index=False, sheet_name="Monthly Attendance")
        style_excel_sheet(writer.sheets["Monthly Attendance"])
    return output.getvalue()


def style_excel_sheet(sheet):
    """Colour the marks, set column widths and keep the names visible while scrolling."""
    for cell in sheet[1]:
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="12263F")
        is_day = str(cell.value).isdigit()
        sheet.column_dimensions[cell.column_letter].width = 4 if is_day else 18 if cell.column <= 2 else 9
    for row in sheet.iter_rows(min_row=2, min_col=3):
        for cell in row:
            cell.alignment = Alignment(horizontal="center")
            if cell.value in STATUS_OF:
                cell.fill = PatternFill("solid", fgColor=TINTS[cell.value].strip("#").upper())
    sheet.freeze_panes = "C2"


def safe_filename(*parts):
    """Return a file name without spaces or special characters."""
    return re.sub(r"[^\w-]+", "_", "_".join(str(part) for part in parts))


# =====================================================================
# 7. SCREEN HELPERS
# =====================================================================
def get_app_css():
    """Return the style sheet for the Streamlit page itself."""
    marks = "".join(
        f'[class*="st-key-day_{code or "N"}_"] button:is(*,:hover,:focus,:active){{background:{background};border-color:{border};color:{ink}}}'
        for code, background, border, ink in (
            ("P", TINTS["P"], "#9fd8d1", "#0a5d55"), ("A", COLORS["A"], COLORS["A"], "#fff"),
            ("L", COLORS["L"], COLORS["L"], "#17212e"), ("", "#fff", "#d5dce4", "#5b6877"))
    )
    return f"""<style>
.block-container{{max-width:1360px;padding:3.2rem 2.5rem 4rem}}
[data-testid="stSidebarNav"]::before{{content:"Security Attendance";display:block;color:#fff;font-size:1.2rem;font-weight:650;padding:0 .6rem 1rem}}
h1{{font-size:1.9rem!important;padding-bottom:.2rem!important}}
[class*="st-key-day_"] button{{min-height:58px;border-radius:10px}}
[class*="st-key-day_"] button:hover{{box-shadow:0 0 0 2px #12263f}}
[class*="st-key-day_"] button p{{line-height:1.3}}
{marks}
.weekday{{text-align:center;color:#5b6877;font-size:13px;font-weight:600}}
</style>"""


def show(content):
    """Show a piece of report HTML on the screen."""
    st.html(f'<div class="att">{content}</div>')


def flash(text):
    """Remember a success message, so it is still visible after the page refreshes."""
    st.session_state["flash"] = text


def show_flash():
    """Show the remembered success message once."""
    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"), icon=":material/check_circle:")


def page_heading(title, help_text):
    """Show the page title, one line of help, and any success message."""
    st.title(title)
    st.caption(help_text)
    show_flash()


def go_to(name):
    """Open another screen."""
    st.switch_page(st.session_state["pages"][name])


def period_picker(key, year, month, columns):
    """Show month and year inputs in the given columns. Returns (year, month)."""
    month = columns[0].selectbox("Month", range(1, 13), index=month - 1, format_func=lambda m: calendar.month_name[m], key=f"{key}_month")
    year = columns[1].number_input("Year", 2020, 2100, year, key=f"{key}_year")
    return int(year), int(month)


def report_filters(key):
    """Show the project / month / year row. Returns (year, month, project)."""
    columns = st.columns([2, 1, 1])
    project = columns[0].selectbox("Project", [ALL_PROJECTS, *list_projects()], key=f"{key}_project")
    return (*period_picker(key, *get_default_period(), columns[1:]), project)


def mark_columns(last_day):
    """Return the editor settings for the day columns: type P, A or L."""
    return {
        str(day): st.column_config.TextColumn(str(day), width=58, max_chars=1, validate="^[PALpal]?$")
        for day in range(1, last_day + 1)
    }


def has_employees():
    """Tell the user what to do first when nobody is registered. Returns True if somebody is."""
    if len(load_employees()):
        return True
    st.info("No employees yet. Scan a timesheet, which registers them for you, or add them on the Employees page.",
            icon=":material/group_add:")
    if st.button("Scan a timesheet", type="primary", icon=":material/document_scanner:"):
        go_to("scan")
    return False


# =====================================================================
# 8. SCREENS
# =====================================================================

# ---------- Dashboard ----------
def dashboard_screen():
    """Show the newest month at a glance."""
    page_heading("ABC Manpower W.L.L Attendance Dashboard", "The newest month with saved attendance.")
    actions = st.columns(3)
    for column, name, label, icon in zip(
        actions, ("scan", "edit", "report"), ("Scan a timesheet", "Edit saved attendance", "Open monthly report"),
        ("document_scanner", "edit_calendar", "monitoring"),
    ):
        if column.button(label, icon=f":material/{icon}:", width="stretch", type="primary" if name == "scan" else "secondary"):
            go_to(name)

    if load_attendance().empty:
        show('<div class="card empty"><h3>No attendance yet</h3>Scan your first timesheet and the charts will appear here.</div>')
        return
    year, month = get_default_period()
    table = build_monthly_table(year, month)
    show(banner_html(f"{calendar.month_name[month]} {year}", ALL_PROJECTS, count_marks(table)) + overview_html(table)
         + card_html("Highest absence", risk_bars_html(analyse_risk(year, month).head(5))))


# ---------- Scan & save ----------
def scan_screen():
    """Upload a timesheet, read it, correct it, save it."""
    page_heading("Scan timesheet", "Upload a PDF or photo, check what was read, then save.")
    with st.container(border=True):
        upload = st.file_uploader("Timesheet file", type=["pdf", "png", "jpg", "jpeg"])
        if st.button("Read timesheet", type="primary", icon=":material/document_scanner:", disabled=upload is None):
            run_scan(upload.name, upload.getvalue())

    scan = st.session_state.get("scan")
    if not scan:
        return
    for problem in scan["problems"]:
        st.warning(problem, icon=":material/warning:")
    for number, page in enumerate(scan["pages"], start=1):
        scan_page_review(page, number, scan["id"])


def run_scan(filename, data):
    """Read the file and remember the result, so it survives a visit to another screen."""
    st.session_state.pop("scan", None)
    try:
        with st.spinner("Reading the timesheet..."):
            pages, problems = scan_file(filename, data)
    except Exception as error:
        st.error(f"This file could not be read: {error}", icon=":material/error:")
        return
    number = st.session_state.get("scan_number", 0) + 1
    st.session_state["scan_number"] = number
    st.session_state["scan"] = {"id": number, "pages": pages, "problems": problems}


def scan_page_review(page, number, scan_id):
    """Show one scanned page: picture, month, editable marks, checks and the save button."""
    key = f"scan{scan_id}_{number}"
    today = date.today()
    show(banner_html(f"Page {number}", f"{len(page['rows'])} employees read"))
    with st.expander("Show the scanned sheet", icon=":material/image:"):
        st.image(page["image"], width="stretch")

    if not page["period"]:
        st.warning("The month was not found on the sheet. Please choose it.", icon=":material/calendar_month:")
    remembered = page.setdefault("chosen", page["period"] or (today.year, today.month))
    year, month = page["chosen"] = period_picker(key, *remembered, st.columns([1, 1, 2]))

    st.subheader("Correct any mistakes")
    st.caption("Click a cell and type P (present), A (absent) or L (leave). Names and projects can be corrected too.")
    sheet = table_to_sheet(scan_editor(page, key, days_in(year, month)))
    show_scan_preview(sheet, {row["id"]: row["check"] for row in page["rows"]}, year, month)
    save_scan_button(sheet, year, month, key)


def scan_editor(page, key, last_day):
    """Show the editable table of scanned marks. Corrections survive a visit to another screen."""
    editor_key = f"{key}_editor_{last_day}"
    if editor_key not in st.session_state:
        page["start"] = page.get("edited", scan_to_table(page["rows"]))
    page["edited"] = st.data_editor(
        page["start"], key=editor_key, hide_index=True, width="stretch", num_rows="dynamic",
        column_order=[*EMPLOYEE_COLUMNS, *map(str, range(1, last_day + 1))],
        column_config={
            "Employee ID": st.column_config.TextColumn(pinned=True, width=90),
            "Employee Name": st.column_config.TextColumn(width=130), "Project": st.column_config.TextColumn(width=100),
            **mark_columns(last_day)},
    )
    return page["edited"]


def show_scan_preview(sheet, checks, year, month):
    """Show the marks in colour, with everything that needs a look."""
    if not sheet:
        return
    days = range(1, days_in(year, month) + 1)
    table = add_totals(pd.DataFrame([
        {"Employee ID": row["id"], "Employee Name": row["name"], **{str(d): row["marks"].get(d, "") for d in days}} for row in sheet]))
    show(card_html("Preview", heatmap_html(table, year, month) + legend_html()))
    notes = list_scan_notes(sheet, checks, year, month)
    if notes:
        st.warning("**Please check before saving**\n\n" + "\n".join(f"- {plain_markdown(note)}" for note in notes), icon=":material/visibility:")


def plain_markdown(text):
    """Stop text that came from a scan from being formatted as Markdown."""
    return re.sub(r"([\\`*_\[\]<>$#|~:])", r"\\\1", text)


def save_scan_button(sheet, year, month, key):
    """Save the scan. Asks first when different saved marks would be replaced."""
    replaced = find_overwrites(sheet, year, month)
    agreed = True
    if replaced:
        agreed = st.checkbox(f"Replace {replaced} saved marks that are different from this sheet", key=f"{key}_agree")
    if st.button("Save attendance", type="primary", icon=":material/save:", key=f"{key}_save", disabled=not agreed):
        try:
            flash(save_scanned_sheet(sheet, year, month))
        except ValueError as error:
            st.error(str(error), icon=":material/error:")
            return
        st.rerun()


# ---------- Edit saved attendance ----------
def edit_screen():
    """Change attendance that is already saved. Nothing is written until Save is pressed."""
    page_heading("Edit saved attendance", "Change or clear marks that are already saved. Nothing changes until you press Save.")
    if not has_employees():
        return
    pending = st.session_state.setdefault("pending", {})
    saved = load_saved_codes()
    year, month, project = report_filters("edit")
    view = st.segmented_control("Edit by", ["Calendar", "Whole month table"], default="Calendar", required=True, key="edit_view")
    table = build_monthly_table(year, month, project)
    if table.empty:
        st.info("Nobody is on this project in this month.")
        return
    if view == "Calendar":
        calendar_editor(table, saved, pending, year, month)
    else:
        month_editor(table, saved, pending, year, month, project)
    show_pending(pending, saved)


def set_pending(employee, day_text, code, saved, pending):
    """Remember one edit, or forget it when it equals what is saved."""
    if saved.get((employee, day_text), "") == code:
        pending.pop((employee, day_text), None)
    else:
        pending[(employee, day_text)] = code


def merge_pending(table, pending, year, month):
    """Return the monthly table with unsaved edits applied."""
    table = table.copy()
    row_of = {employee: index for index, employee in table["Employee ID"].items()}
    for (employee, day_text), code in pending.items():
        if day_text.startswith(f"{year}-{month:02d}-") and employee in row_of:
            table.loc[row_of[employee], str(int(day_text[-2:]))] = code
    return add_totals(table)


def calendar_editor(table, saved, pending, year, month):
    """Show one employee's month as a calendar. Each click changes the day."""
    names = dict(zip(table["Employee ID"], table["Employee Name"]))
    employee = st.selectbox("Employee", list(names), format_func=lambda i: f"{names[i]} · {i}", key="edit_employee")
    st.caption("Click a day to change it: Present → Absent → Leave → no record.")
    for column, name in zip(st.columns(7, gap="small"), calendar.day_abbr):
        column.html(f'<div class="weekday">{name}</div>')
    for week in calendar.monthcalendar(year, month):
        for column, day in zip(st.columns(7, gap="small"), week):
            if day:
                day_text = f"{year}-{month:02d}-{day:02d}"
                code = pending.get((employee, day_text), saved.get((employee, day_text), ""))
                column.button(
                    f"**{day}**  \n{STATUS_OF.get(code, 'No record')}", key=f"day_{code or 'N'}_{day}", width="stretch",
                    on_click=set_pending, args=(employee, day_text, NEXT_CODE[code], saved, pending))


def month_editor(table, saved, pending, year, month, project):
    """Show everyone's month as a table that can be typed or pasted into."""
    st.caption("Click a cell and type P, A or L. Press Delete to clear it. You can also paste cells from Excel.")
    last_day = days_in(year, month)
    key = f"grid_{project}_{year}_{month}_{st.session_state.get('grid_version', 0)}"
    if key not in st.session_state:  # first look, or back from another view: start from the current state
        st.session_state["grid_start"] = merge_pending(table, pending, year, month)
    edited = st.data_editor(
        st.session_state["grid_start"], key=key, hide_index=True, width="stretch",
        column_order=["Employee Name", "Employee ID", *map(str, range(1, last_day + 1))], disabled=["Employee ID", "Employee Name"],
        column_config={"Employee Name": st.column_config.TextColumn(pinned=True, width=130),
                       "Employee ID": st.column_config.TextColumn(width=90), **mark_columns(last_day)},
    )
    for row in edited.fillna("").to_dict("records"):
        for day in range(1, last_day + 1):
            set_pending(row["Employee ID"], f"{year}-{month:02d}-{day:02d}", str(row[str(day)]).strip().upper(), saved, pending)
    preview = merge_pending(table, pending, year, month)
    show(card_html("Preview", heatmap_html(preview, year, month, changed=set(pending)) + legend_html()))


def show_pending(pending, saved):
    """List the unsaved edits with the Save and Discard buttons."""
    if not pending:
        st.caption("No unsaved changes.")
        return
    names = {**dict(zip(load_attendance()["Employee ID"], load_attendance()["Employee Name"])),
             **dict(zip(load_employees()["Employee ID"], load_employees()["Employee Name"]))}
    show(card_html(f"Unsaved changes ({len(pending)})", table_html(pd.DataFrame([
        {"Employee": f"{names.get(employee, '')} · {employee}", "Date": f"{date.fromisoformat(day):%a %d %b %Y}",
         "Saved now": STATUS_OF.get(saved.get((employee, day)), "No record"), "Will become": STATUS_OF.get(code, "No record")}
        for (employee, day), code in sorted(pending.items())]))))
    save, discard, _ = st.columns([1, 1, 3])
    if save.button(f"Save changes ({len(pending)})", type="primary", icon=":material/save:", width="stretch"):
        apply_changes(pending)
        finish_editing(f"{len(pending)} changes saved.")
    if discard.button("Discard", icon=":material/undo:", width="stretch"):
        finish_editing("Changes discarded.")


def finish_editing(message):
    """Forget the edits, start a fresh table and refresh the page."""
    st.session_state["pending"] = {}
    st.session_state["grid_version"] = st.session_state.get("grid_version", 0) + 1
    flash(message)
    st.rerun()


# ---------- Mark attendance by hand ----------
def mark_screen():
    """Enter attendance for one date: a whole project, or a single employee."""
    page_heading("Mark attendance", "Enter attendance by hand for one date.")
    if not has_employees():
        return
    employees = load_employees()
    columns = st.columns([2, 2, 1])
    project = columns[0].selectbox("Project", [ALL_PROJECTS, *sorted(employees["Project"].unique())])
    people = employees if project == ALL_PROJECTS else employees[employees["Project"] == project]
    labels = {row["Employee ID"]: f"{row['Employee Name']} · {row['Employee ID']}" for _, row in people.iterrows()}
    chosen = columns[1].selectbox("Employee", [None, *labels], format_func=lambda i: labels.get(i, "Everyone on this project" if project != ALL_PROJECTS else "Everyone"))
    day = columns[2].date_input("Date", date.today())
    if chosen:
        people = people[people["Employee ID"] == chosen]
    mark_form(people, day)


def mark_form(people, day):
    """Show Present / Absent / Leave buttons for each person and save them together."""
    saved = load_saved_codes()
    already = sum((employee, str(day)) in saved for employee in people["Employee ID"])
    if already:
        st.info(f"{already} of {len(people)} already have a mark for {day:%d %B %Y}. It is shown below, and saving replaces it.")
    records = []
    with st.form("mark_form"):
        for _, person in people.iterrows():
            name, choice = st.columns([2, 3], vertical_alignment="center")
            name.html(f'<div class="att"><b>{esc(person["Employee Name"])}</b> · {esc(person["Employee ID"])} · {esc(person["Project"])}</div>')
            code = saved.get((person["Employee ID"], str(day)), "P")
            status = choice.segmented_control(
                f"Status of {person['Employee Name']}", list(CODE_OF), default=STATUS_OF[code], required=True,
                label_visibility="collapsed", key=f"mark_{day}_{person['Employee ID']}")
            records.append([str(day), *person[EMPLOYEE_COLUMNS], status])
        pressed = st.form_submit_button("Save attendance", type="primary", icon=":material/save:")
    if pressed:
        added, replaced = upsert_attendance(records)
        flash(f"{day:%d %B %Y}: {added} added, {replaced} replaced.")
        st.rerun()


# ---------- Employees ----------
def employees_screen():
    """Register new employees and edit existing ones."""
    page_heading("Employees", "Register guards, or correct a name or project.")
    employees = load_employees()
    new, change = st.tabs(["Register new", "Edit details"])
    with new:
        employee_form("new", "", "", "", register_employee, "Register employee")
    with change:
        if employees.empty:
            st.caption("No employees yet.")
        else:
            people = employees.set_index("Employee ID")
            chosen = st.selectbox("Employee to edit", list(people.index), format_func=lambda i: f"{people.loc[i, 'Employee Name']} · {i}")
            employee_form(f"edit_{chosen}", chosen, *people.loc[chosen, ["Employee Name", "Project"]], update_employee, "Save details")
    if len(employees):
        show(card_html(f"Registered employees ({len(employees)})", table_html(employees)))


def employee_form(key, employee_id, name, project, action, label):
    """Show the ID / name / project form and run `action` with the values."""
    with st.form(key, clear_on_submit=False):
        columns = st.columns(3)
        values = (columns[0].text_input("Employee ID", employee_id, disabled=bool(employee_id), placeholder="EMP004"),
                  columns[1].text_input("Employee name", name), columns[2].text_input("Project", project))
        pressed = st.form_submit_button(label, type="primary")
    if pressed:
        try:
            action(*values)
        except ValueError as error:
            st.error(str(error), icon=":material/error:")
            return
        flash(f"{values[1].strip()} saved.")
        st.rerun()


# ---------- Monthly report ----------
def report_screen():
    """Show the graphical monthly report with HTML and Excel downloads."""
    page_heading("Monthly report", "Download the web page to share or print it. It opens in any browser without internet.")
    period = report_filters("report")
    year, month, project = period

    table = build_monthly_table(*period)
    names = dict(zip(table["Employee ID"], table["Employee Name"]))
    employee = st.selectbox(
        "Employee", [None, *names], key=f"report_employee_{project}",   # key per project: list changes with project
        format_func=lambda i: "All employees" if i is None else f"{names[i]} · {i}")
    shown = table if employee is None else table[table["Employee ID"] == employee]

    name = safe_filename("Attendance", project, employee or "", year, f"{month:02d}")
    web, excel, _ = st.columns([1, 1, 1])
    web.download_button("Graphical report (HTML)", report_page_html(*period, employee), f"{name}.html", "text/html",
                        type="primary", icon=":material/download:", width="stretch")
    excel.download_button("Excel", to_excel(shown), f"{name}.xlsx",
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", icon=":material/table:", width="stretch")
    show(monthly_view_html(*period, employee))


# ---------- Risk analysis ----------
def risk_screen():
    """Show absence risk and unusual patterns for a month."""
    page_heading("Absence risk", f"Medium risk starts at {MEDIUM_RISK}% absence, high risk at {HIGH_RISK}%. "
                 f"With {MIN_PEOPLE_FOR_AI} or more employees, AI also looks for unusual patterns.")
    year, month, project = report_filters("risk")
    risk = analyse_risk(year, month, project)
    if risk.empty:
        st.info("No attendance saved for this month.")
        return
    counts = risk["Risk Level"].value_counts()
    show(cards_html([(f"{level} risk", int(counts.get(level, 0)), COLORS[code]) for level, code in (("High", "A"), ("Medium", "L"), ("Low", "P"))])
         + card_html("Absence rate", risk_bars_html(risk)) + card_html("Details", table_html(risk)))
    st.download_button("Risk report (CSV)", risk.to_csv(index=False), f"{safe_filename('Risk', project, year, f'{month:02d}')}.csv", "text/csv",
                       icon=":material/download:")


# ---------- All records ----------
def records_screen():
    """List every saved record, newest first."""
    page_heading("All records", "Every saved mark, newest first. To change one, use Edit saved attendance.")
    attendance = load_attendance().sort_values(["Date", "Employee ID"], ascending=[False, True])
    if attendance.empty:
        st.info("No attendance records yet.")
        return
    search = st.text_input("Search", placeholder="Name, employee ID, project, date or status", icon=":material/search:").strip()
    if search:
        found = attendance.apply(lambda column: column.str.contains(search, case=False, regex=False)).any(axis=1)
        attendance = attendance[found]
    st.download_button("Download these records (CSV)", attendance.to_csv(index=False), "attendance_report.csv", "text/csv", icon=":material/download:")
    show(card_html(f"Showing {min(len(attendance), 500)} of {len(attendance)} records", table_html(attendance.head(500))))


# =====================================================================
# 9. START THE APP
# =====================================================================
def build_pages():
    """Return the menu: {group: {name: page}}."""
    return {
        "Overview": {"home": st.Page(dashboard_screen, title="Dashboard", icon=":material/dashboard:", default=True)},
        "Attendance": {
            "scan": st.Page(scan_screen, title="Scan timesheet", icon=":material/document_scanner:", url_path="scan"),
            "edit": st.Page(edit_screen, title="Edit saved", icon=":material/edit_calendar:", url_path="edit"),
            "mark": st.Page(mark_screen, title="Mark attendance", icon=":material/how_to_reg:", url_path="mark"),
            "people": st.Page(employees_screen, title="Employees", icon=":material/group:", url_path="employees"),
        },
        "Reports": {
            "report": st.Page(report_screen, title="Monthly report", icon=":material/monitoring:", url_path="report"),
            "risk": st.Page(risk_screen, title="Absence risk", icon=":material/psychology:", url_path="risk"),
            "records": st.Page(records_screen, title="All records", icon=":material/list_alt:", url_path="records"),
        },
    }


def main():
    """Set up the page, the styles and the menu, then run the chosen screen."""
    st.set_page_config(page_title="Security Attendance", page_icon=":material/shield_person:", layout="wide")
    st.html(get_report_css() + get_app_css())
    groups = build_pages()
    st.session_state["pages"] = {name: page for group in groups.values() for name, page in group.items()}
    st.navigation({title: list(group.values()) for title, group in groups.items()}).run()


if __name__ == "__main__":
    main()
