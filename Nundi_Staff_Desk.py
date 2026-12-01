"""
Nundi Staff Desk
================
Desktop Attendance & Daily Work Tracker for Nundi & Associates (Chartered Accountants)
Created for: CA Chintu Paul, Partner

Single-file Windows desktop application built with Tkinter, OpenPyXL, ReportLab,
Pillow, MSS, and Pynput.
"""

import os
import sys
import json
import time
import ctypes
import calendar
import datetime
import threading
import subprocess
from pathlib import Path
from collections import defaultdict

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# ---------------------------------------------------------------------------
# 1. WINDOWS DPI AWARENESS
# ---------------------------------------------------------------------------
def enable_windows_dpi_awareness():
    """Enable crisp high-DPI rendering on Windows."""
    if sys.platform != "win32":
        return
    try:
        # Windows 8.1+ Per-Monitor DPI Awareness
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            # Windows Vista/7/8 System DPI Awareness fallback
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


enable_windows_dpi_awareness()

# ---------------------------------------------------------------------------
# 2. REQUIRED & OPTIONAL LIBRARY IMPORTS
# ---------------------------------------------------------------------------
MISSING_LIBS = []

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
except ImportError:
    openpyxl = None
    MISSING_LIBS.append("openpyxl")

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = None
    ImageTk = None
    MISSING_LIBS.append("Pillow")

try:
    import mss
except ImportError:
    mss = None
    MISSING_LIBS.append("mss")

try:
    from pynput import mouse as pynput_mouse, keyboard as pynput_keyboard
except ImportError:
    pynput_mouse = None
    pynput_keyboard = None
    MISSING_LIBS.append("pynput")

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch, mm
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
        PageBreak,
        Image as RLImage,
    )
    from reportlab.pdfgen import canvas as rl_canvas
except ImportError:
    rl_canvas = None
    MISSING_LIBS.append("reportlab")

# Optional Windows automation libraries (app works fine if missing)
try:
    import win32gui  # type: ignore
    HAS_PYWIN32 = True
except ImportError:
    win32gui = None
    HAS_PYWIN32 = False

try:
    import uiautomation  # type: ignore
    HAS_UIAUTOMATION = True
except ImportError:
    uiautomation = None
    HAS_UIAUTOMATION = False


# ---------------------------------------------------------------------------
# 3. APPLICATION CONSTANTS & CONFIGURATION
# ---------------------------------------------------------------------------
APP_TITLE = "Nundi Staff Desk"
FIRM_NAME = "Nundi & Associates"
AUTHOR_NAME = "CA Chintu Paul, Partner"
WINDOW_TITLE = f"{APP_TITLE} — {FIRM_NAME} | {AUTHOR_NAME}"

APP_DIR = Path(__file__).resolve().parent
SETTINGS_FILE = APP_DIR / "nundi_staff_desk_settings.json"

ATTENDANCE_SHEET_CANDIDATES = ["Attendance", "Sheet1"]
WORK_SHEET_NAME = "Daily Work"

ATTENDANCE_HEADERS = ["Sl.No", "Name of Attendee", "Date", "Attendance (Yes/No)"]
WORK_HEADERS = [
    "Sl.No",
    "Date",
    "Name",
    "Role",
    "Client Name",
    "Work Category",
    "Task Description",
    "Start Time",
    "End Time",
    "Hours",
    "Status",
    "Remarks",
    "Work Proof",
]

ROLES = ["Partner", "Staff", "Employee", "Article"]
WORK_CATEGORIES = [
    "Audit",
    "GST",
    "Income Tax",
    "TDS",
    "ROC/Company Law",
    "Accounting",
    "Banking/Loan",
    "Others",
]
WORK_STATUSES = ["Pending", "In Progress", "Done"]
ATTENDANCE_VALUES = ["Yes", "No"]

# Color Palette
CLR_NAVY = "#1B365D"
CLR_NAVY_DARK = "#122540"
CLR_ACCENT = "#2B6CB0"
CLR_BG = "#F4F6F9"
CLR_CARD = "#FFFFFF"
CLR_BORDER = "#D1D9E6"
CLR_TEXT = "#1E293B"
CLR_MUTED = "#64748B"
CLR_GREEN_BG = "#DCFCE7"
CLR_GREEN_FG = "#166534"
CLR_RED_BG = "#FEE2E2"
CLR_RED_FG = "#991B1B"
CLR_AMBER_BG = "#FEF3C7"
CLR_AMBER_FG = "#92400E"


# ---------------------------------------------------------------------------
# 4. HELPER FUNCTIONS (DATES, TIMES, FILES, SETTINGS)
# ---------------------------------------------------------------------------
def parse_date_flexible(value):
    """Parse a date from Excel cell, datetime, serial number, or string formats into datetime.date."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    # Handle Excel numeric serial dates (e.g. 46354)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            if 1 <= float(value) <= 100000:
                return (datetime.datetime(1899, 12, 30) + datetime.timedelta(days=float(value))).date()
        except Exception:
            pass
    text = str(value).strip()
    if not text:
        return None
    for fmt in (
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d.%m.%Y",
        "%d/%m/%Y",
        "%Y/%m/%d",
        "%Y.%m.%d",
        "%d-%m-%y",
        "%d.%m.%y",
        "%d/%m/%y",
        "%d-%b-%Y",
        "%d %b %Y",
        "%d-%b-%y",
        "%d %b %y",
        "%m/%d/%Y",
        "%Y-%m-%d %H:%M:%S",
        "%d-%m-%Y %H:%M:%S",
        "%d.%m.%Y %H:%M:%S",
        "%d/%m/%Y %H:%M:%S",
    ):
        try:
            return datetime.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def format_date_iso(d):
    """Format a date object or string to YYYY-MM-DD."""
    if isinstance(d, (datetime.date, datetime.datetime)):
        return d.strftime("%Y-%m-%d")
    parsed = parse_date_flexible(d)
    return parsed.strftime("%Y-%m-%d") if parsed else str(d or "").strip()


def parse_time_minutes(time_str):
    """Parse 'HH:MM', 'HH:MM AM/PM', or datetime.time into minutes since midnight."""
    if time_str is None or time_str == "":
        return None
    if isinstance(time_str, datetime.time):
        return time_str.hour * 60 + time_str.minute
    if isinstance(time_str, datetime.datetime):
        return time_str.hour * 60 + time_str.minute
    text = str(time_str).strip().upper()
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p", "%H"):
        try:
            t = datetime.datetime.strptime(text, fmt).time()
            return t.hour * 60 + t.minute
        except ValueError:
            continue
    return None


def calculate_hours(start_str, end_str):
    """Compute hours between Start Time and End Time as a float rounded to 2 decimals."""
    s_min = parse_time_minutes(start_str)
    e_min = parse_time_minutes(end_str)
    if s_min is None or e_min is None:
        return 0.0
    diff = e_min - s_min
    if diff < 0:
        # Handle overnight wrap if end time is past midnight
        diff += 24 * 60
    return round(diff / 60.0, 2)


def normalize_attendance(val):
    """Normalize Yes/No attendance values."""
    text = str(val or "").strip().lower()
    if text in ("yes", "y", "present", "p", "1", "true"):
        return "Yes"
    if text in ("no", "n", "absent", "a", "0", "false"):
        return "No"
    return "Yes" if text else "No"


def normalize_choice(val, choices, default):
    """Case-insensitive match against a list of canonical choices."""
    text = str(val or "").strip()
    if not text:
        return default
    for c in choices:
        if text.lower() == c.lower():
            return c
    return text


def open_file_with_default_app(filepath):
    """Open a file using the OS default application."""
    try:
        path_str = str(filepath)
        if sys.platform == "win32":
            os.startfile(path_str)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path_str])
        else:
            subprocess.Popen(["xdg-open", path_str])
    except Exception as exc:
        messagebox.showwarning(
            APP_TITLE,
            f"File was saved, but could not be opened automatically:\n{exc}",
        )


def get_active_window_title():
    """Optionally get the active window title using pywin32 if installed."""
    if not HAS_PYWIN32 or win32gui is None:
        return ""
    try:
        hwnd = win32gui.GetForegroundWindow()
        return win32gui.GetWindowText(hwnd) or ""
    except Exception:
        return ""


def load_settings():
    """Load saved application settings from JSON."""
    default_settings = {
        "last_excel_path": "",
        "work_proof_enabled": True,
        "idle_monitor_enabled": True,
    }
    if SETTINGS_FILE.exists():
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                default_settings.update(data)
        except Exception:
            pass
    return default_settings


def save_settings(settings):
    """Persist application settings to JSON."""
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# 5. EXCEL DATA MANAGER
# ---------------------------------------------------------------------------
class ExcelDataManager:
    """Handles reading and writing Attendance and Daily Work sheets in .xlsx files."""

    def __init__(self, filepath=None):
        self.filepath = Path(filepath) if filepath else None

    def set_file(self, filepath):
        self.filepath = Path(filepath) if filepath else None

    @staticmethod
    def create_new_workbook(filepath):
        """Create a brand new .xlsx file with Attendance and Daily Work sheets."""
        wb = openpyxl.Workbook()
        ws_att = wb.active
        ws_att.title = "Attendance"
        ws_att.append(ATTENDANCE_HEADERS)

        ws_work = wb.create_sheet(title=WORK_SHEET_NAME)
        ws_work.append(WORK_HEADERS)

        for ws in (ws_att, ws_work):
            for col_idx in range(1, ws.max_column + 1):
                cell = ws.cell(row=1, column=col_idx)
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="1B365D")
        wb.save(filepath)

    def _find_attendance_sheet(self, wb):
        """Locate the Attendance sheet without damaging other sheets."""
        for name in wb.sheetnames:
            if name.strip().lower() == "attendance":
                return wb[name]
        for name in wb.sheetnames:
            if name.strip().lower() != WORK_SHEET_NAME.lower():
                return wb[name]
        ws = wb.create_sheet(title="Attendance", index=0)
        ws.append(ATTENDANCE_HEADERS)
        return ws

    def _ensure_work_sheet(self, wb):
        """Find or create the 'Daily Work' sheet without modifying the attendance sheet."""
        for name in wb.sheetnames:
            if name.strip().lower() == WORK_SHEET_NAME.lower():
                return wb[name], False
        ws = wb.create_sheet(title=WORK_SHEET_NAME)
        ws.append(WORK_HEADERS)
        for col_idx in range(1, len(WORK_HEADERS) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1B365D")
        return ws, True

    def load_all(self):
        """Load attendance rows and daily work rows from the Excel file."""
        if not self.filepath or not self.filepath.exists():
            return [], [], False

        wb = openpyxl.load_workbook(self.filepath, data_only=True)
        ws_att = self._find_attendance_sheet(wb)

        # Parse Attendance sheet
        att_rows = []
        headers_att = [
            str(ws_att.cell(row=1, column=c).value or "").strip().lower()
            for c in range(1, ws_att.max_column + 1)
        ]

        # Flexible column lookup
        def find_col(headers, keywords, default_idx):
            for idx, h in enumerate(headers):
                for kw in keywords:
                    if kw in h:
                        return idx
            return default_idx

        c_sl = find_col(headers_att, ["sl", "s.no", "serial"], 0)
        c_name = find_col(headers_att, ["name", "attendee", "employee", "staff"], 1)
        c_date = find_col(headers_att, ["date"], 2)
        c_att = find_col(headers_att, ["attendance", "present", "status"], 3)

        for r in range(2, ws_att.max_row + 1):
            row_vals = [ws_att.cell(row=r, column=c).value for c in range(1, max(4, ws_att.max_column) + 1)]
            if all(v is None or str(v).strip() == "" for v in row_vals):
                continue
            name_val = str(row_vals[c_name] if c_name < len(row_vals) and row_vals[c_name] is not None else "").strip()
            if not name_val:
                continue
            sl_val = row_vals[c_sl] if c_sl < len(row_vals) and row_vals[c_sl] is not None else len(att_rows) + 1
            date_raw = row_vals[c_date] if c_date < len(row_vals) else ""
            date_str = format_date_iso(date_raw)
            att_raw = row_vals[c_att] if c_att < len(row_vals) else "Yes"
            att_rows.append({
                "sl_no": sl_val,
                "name": name_val,
                "date": date_str,
                "attendance": normalize_attendance(att_raw),
            })

        # Ensure Daily Work sheet exists (create if missing without damaging Attendance)
        ws_work, created_work = self._ensure_work_sheet(wb)
        if created_work:
            try:
                wb.save(self.filepath)
            except PermissionError:
                pass

        # Parse Daily Work sheet
        work_rows = []
        headers_work = [
            str(ws_work.cell(row=1, column=c).value or "").strip().lower()
            for c in range(1, ws_work.max_column + 1)
        ]

        def wcol(keywords, default_idx):
            return find_col(headers_work, keywords, default_idx)

        wc_sl = wcol(["sl", "s.no"], 0)
        wc_date = wcol(["date"], 1)
        wc_name = wcol(["name"], 2)
        wc_role = wcol(["role"], 3)
        wc_client = wcol(["client"], 4)
        wc_cat = wcol(["category", "work category"], 5)
        wc_task = wcol(["task", "description"], 6)
        wc_start = wcol(["start"], 7)
        wc_end = wcol(["end"], 8)
        wc_hrs = wcol(["hour"], 9)
        wc_status = wcol(["status"], 10)
        wc_rem = wcol(["remark"], 11)
        wc_proof = wcol(["proof", "screenshot"], 12)

        for r in range(2, ws_work.max_row + 1):
            max_c = max(13, ws_work.max_column)
            vals = [ws_work.cell(row=r, column=c).value for c in range(1, max_c + 1)]
            if all(v is None or str(v).strip() == "" for v in vals):
                continue

            def g(idx, default=""):
                if idx < len(vals) and vals[idx] is not None:
                    return vals[idx]
                return default

            start_s = str(g(wc_start, "")).strip()
            end_s = str(g(wc_end, "")).strip()
            hrs_raw = g(wc_hrs, "")
            try:
                hrs_val = round(float(hrs_raw), 2) if str(hrs_raw).strip() != "" else calculate_hours(start_s, end_s)
            except ValueError:
                hrs_val = calculate_hours(start_s, end_s)

            work_rows.append({
                "sl_no": g(wc_sl, len(work_rows) + 1),
                "date": format_date_iso(g(wc_date, "")),
                "name": str(g(wc_name, "")).strip(),
                "role": normalize_choice(g(wc_role, "Staff"), ROLES, "Staff"),
                "client": str(g(wc_client, "")).strip(),
                "category": normalize_choice(g(wc_cat, "Others"), WORK_CATEGORIES, "Others"),
                "task": str(g(wc_task, "")).strip(),
                "start_time": start_s,
                "end_time": end_s,
                "hours": hrs_val,
                "status": normalize_choice(g(wc_status, "Pending"), WORK_STATUSES, "Pending"),
                "remarks": str(g(wc_rem, "")).strip(),
                "work_proof": str(g(wc_proof, "")).strip(),
            })

        wb.close()
        return att_rows, work_rows, created_work

    def save_attendance(self, att_rows):
        """Write attendance records back to the Attendance sheet, preserving other sheets."""
        if not self.filepath:
            raise ValueError("No Excel file selected.")
        wb = openpyxl.load_workbook(self.filepath)
        ws = self._find_attendance_sheet(wb)

        # Clear existing data rows while keeping header row
        if ws.max_row > 1:
            ws.delete_rows(2, ws.max_row - 1)

        # Ensure standard headers if row 1 is empty
        if not ws.cell(row=1, column=1).value:
            for idx, h in enumerate(ATTENDANCE_HEADERS, start=1):
                ws.cell(row=1, column=idx, value=h)

        for idx, row in enumerate(att_rows, start=1):
            row["sl_no"] = idx
            ws.append([idx, row["name"], row["date"], row["attendance"]])

        wb.save(self.filepath)
        wb.close()

    def save_daily_work(self, work_rows):
        """Write daily work records back to the 'Daily Work' sheet, preserving Attendance."""
        if not self.filepath:
            raise ValueError("No Excel file selected.")
        wb = openpyxl.load_workbook(self.filepath)
        ws, _ = self._ensure_work_sheet(wb)

        if ws.max_row > 1:
            ws.delete_rows(2, ws.max_row - 1)

        for idx, h in enumerate(WORK_HEADERS, start=1):
            ws.cell(row=1, column=idx, value=h)

        for idx, row in enumerate(work_rows, start=1):
            row["sl_no"] = idx
            ws.append([
                idx,
                row["date"],
                row["name"],
                row["role"],
                row["client"],
                row["category"],
                row["task"],
                row["start_time"],
                row["end_time"],
                row["hours"],
                row["status"],
                row["remarks"],
                row.get("work_proof", ""),
            ])

        wb.save(self.filepath)
        wb.close()


# ---------------------------------------------------------------------------
# 6. IDLE TIME MONITOR (PYNPUT)
# ---------------------------------------------------------------------------
class IdleMonitor:
    """Tracks keyboard & mouse idle time using pynput in a safe, toggleable way."""

    def __init__(self):
        self.last_activity = time.time()
        self.running = False
        self._mouse_listener = None
        self._key_listener = None
        self._lock = threading.Lock()

    def _on_activity(self, *args):
        with self._lock:
            self.last_activity = time.time()

    def start(self):
        if self.running or pynput_mouse is None or pynput_keyboard is None:
            return False
        try:
            self.last_activity = time.time()
            self._mouse_listener = pynput_mouse.Listener(
                on_move=self._on_activity,
                on_click=self._on_activity,
                on_scroll=self._on_activity,
            )
            self._key_listener = pynput_keyboard.Listener(
                on_press=self._on_activity,
            )
            self._mouse_listener.daemon = True
            self._key_listener.daemon = True
            self._mouse_listener.start()
            self._key_listener.start()
            self.running = True
            return True
        except Exception:
            self.stop()
            return False

    def stop(self):
        self.running = False
        for listener in (self._mouse_listener, self._key_listener):
            if listener is not None:
                try:
                    listener.stop()
                except Exception:
                    pass
        self._mouse_listener = None
        self._key_listener = None

    def get_idle_seconds(self):
        with self._lock:
            return max(0, int(time.time() - self.last_activity))


# ---------------------------------------------------------------------------
# 7. SIMPLE TKINTER DATE PICKER DIALOG
# ---------------------------------------------------------------------------
class DatePickerPopup(tk.Toplevel):
    """Lightweight calendar popup with zero external dependencies."""

    def __init__(self, parent, initial_date, callback):
        super().__init__(parent)
        self.title("Select Date")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.callback = callback

        d = parse_date_flexible(initial_date) or datetime.date.today()
        self.year = d.year
        self.month = d.month
        self.selected_date = d

        self.configure(bg=CLR_CARD, padx=10, pady=10)
        self._build_ui()
        self._render_calendar()

    def _build_ui(self):
        nav = tk.Frame(self, bg=CLR_CARD)
        nav.pack(fill="x", pady=(0, 8))

        tk.Button(nav, text="◀", width=3, command=self._prev_month, bg=CLR_BG, relief="flat").pack(side="left")
        self.lbl_month = tk.Label(nav, text="", font=("Segoe UI", 10, "bold"), bg=CLR_CARD, fg=CLR_NAVY)
        self.lbl_month.pack(side="left", expand=True)
        tk.Button(nav, text="▶", width=3, command=self._next_month, bg=CLR_BG, relief="flat").pack(side="right")

        self.grid_frame = tk.Frame(self, bg=CLR_CARD)
        self.grid_frame.pack()

        tk.Button(
            self, text="Today", command=self._pick_today, bg=CLR_NAVY, fg="white", relief="flat", padx=12, pady=3
        ).pack(pady=(8, 0))

    def _render_calendar(self):
        for widget in self.grid_frame.winfo_children():
            widget.destroy()

        self.lbl_month.config(text=f"{calendar.month_name[self.month]} {self.year}")
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        for c, d_name in enumerate(days):
            tk.Label(
                self.grid_frame, text=d_name, width=4, font=("Segoe UI", 8, "bold"), bg=CLR_CARD, fg=CLR_MUTED
            ).grid(row=0, column=c, pady=2)

        cal = calendar.monthcalendar(self.year, self.month)
        for r_idx, week in enumerate(cal, start=1):
            for c_idx, day in enumerate(week):
                if day == 0:
                    tk.Label(self.grid_frame, text="", width=4, bg=CLR_CARD).grid(row=r_idx, column=c_idx)
                else:
                    this_d = datetime.date(self.year, self.month, day)
                    is_sel = this_d == self.selected_date
                    btn = tk.Button(
                        self.grid_frame,
                        text=str(day),
                        width=4,
                        relief="flat",
                        bg=CLR_ACCENT if is_sel else CLR_BG,
                        fg="white" if is_sel else CLR_TEXT,
                        command=lambda dt=this_d: self._select(dt),
                    )
                    btn.grid(row=r_idx, column=c_idx, padx=1, pady=1)

    def _prev_month(self):
        if self.month == 1:
            self.month = 12
            self.year -= 1
        else:
            self.month -= 1
        self._render_calendar()

    def _next_month(self):
        if self.month == 12:
            self.month = 1
            self.year += 1
        else:
            self.month += 1
        self._render_calendar()

    def _pick_today(self):
        self._select(datetime.date.today())

    def _select(self, dt):
        self.callback(dt.strftime("%Y-%m-%d"))
        self.destroy()


# ---------------------------------------------------------------------------
# 8. EXPORT ENGINE (PDF + JSON + EXCEL)
# ---------------------------------------------------------------------------
class NumberedCanvas(rl_canvas.Canvas if rl_canvas else object):
    """ReportLab Canvas subclass that draws 'Page X of Y' and firm footer on every page."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(total_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, total_pages):
        self.saveState()
        width, _ = A4
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.6)
        self.line(18 * mm, 14 * mm, width - 18 * mm, 14 * mm)

        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#475569"))
        self.drawString(18 * mm, 9.5 * mm, f"{APP_TITLE}  |  {FIRM_NAME}")
        self.drawCentredString(width / 2.0, 9.5 * mm, f"Prepared by: {AUTHOR_NAME}")
        self.drawRightString(width - 18 * mm, 9.5 * mm, f"Page {self._pageNumber} of {total_pages}")
        self.restoreState()


def compute_monthly_summary(att_rows, target_month=None):
    """
    Compute Days Present, Days Absent, and Attendance % per person.
    If target_month is 'YYYY-MM', filters to that month; otherwise groups by (Name, YYYY-MM).
    """
    counts = defaultdict(lambda: {"present": 0, "absent": 0})
    for row in att_rows:
        d_str = row.get("date", "")
        ym = d_str[:7] if len(d_str) >= 7 else "Unknown"
        if target_month and ym != target_month:
            continue
        key = (row["name"], ym)
        if row["attendance"] == "Yes":
            counts[key]["present"] += 1
        else:
            counts[key]["absent"] += 1

    summary = []
    for (name, ym), c in sorted(counts.items(), key=lambda x: (x[0][1], x[0][0].lower())):
        total = c["present"] + c["absent"]
        pct = round((c["present"] / total) * 100.0, 1) if total > 0 else 0.0
        summary.append({
            "name": name,
            "month": ym,
            "present": c["present"],
            "absent": c["absent"],
            "total": total,
            "percentage": pct,
        })
    return summary


def export_report_pdf(
    pdf_path,
    att_rows,
    work_rows,
    from_date,
    to_date,
    person_filter="All",
    role_filter="All",
    group_by="person",
):
    """Generate the full PDF report and accompanying report_data.json next to it."""
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    people_set = sorted({r["name"] for r in att_rows} | {w["name"] for w in work_rows if w["name"]})
    working_days = sorted({r["date"] for r in att_rows if r["date"]} | {w["date"] for w in work_rows if w["date"]})
    monthly_summary = compute_monthly_summary(att_rows)

    # Save report_data.json next to the PDF
    json_path = Path(pdf_path).with_name("report_data.json")
    report_payload = {
        "app_title": APP_TITLE,
        "firm_name": FIRM_NAME,
        "created_by": AUTHOR_NAME,
        "created_at": now_str,
        "report_period": {"from": from_date, "to": to_date},
        "filters": {"person": person_filter, "role": role_filter},
        "metrics": {
            "total_people": len(people_set),
            "total_working_days": len(working_days),
            "total_work_entries": len(work_rows),
            "total_attendance_records": len(att_rows),
        },
        "attendance": att_rows,
        "monthly_summary": monthly_summary,
        "daily_work": work_rows,
    }
    with open(json_path, "w", encoding="utf-8") as jf:
        json.dump(report_payload, jf, indent=2)

    # Build PDF using ReportLab
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=20 * mm,
        title=f"{APP_TITLE} - {FIRM_NAME}",
        author=AUTHOR_NAME,
    )

    styles = getSampleStyleSheet()
    style_title = ParagraphStyle(
        "CoverTitle", parent=styles["Title"], fontSize=26, leading=32, textColor=colors.HexColor(CLR_NAVY), spaceAfter=6
    )
    style_firm = ParagraphStyle(
        "CoverFirm", parent=styles["Heading1"], fontSize=18, leading=22, textColor=colors.HexColor(CLR_ACCENT), spaceAfter=4
    )
    style_sub = ParagraphStyle(
        "CoverSub", parent=styles["Normal"], fontSize=11, leading=16, textColor=colors.HexColor("#334155")
    )
    style_h2 = ParagraphStyle(
        "SectionH2", parent=styles["Heading2"], fontSize=14, leading=18, textColor=colors.HexColor(CLR_NAVY), spaceBefore=8, spaceAfter=8
    )
    style_h3 = ParagraphStyle(
        "SectionH3", parent=styles["Heading3"], fontSize=11, leading=15, textColor=colors.HexColor(CLR_ACCENT), spaceBefore=10, spaceAfter=4
    )
    style_cell = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=8, leading=10)

    story = []

    # --- COVER PAGE ---
    story.append(Spacer(1, 30 * mm))
    story.append(Paragraph(APP_TITLE, style_title))
    story.append(Paragraph(FIRM_NAME, style_firm))
    story.append(Paragraph("Chartered Accountants — Staff Attendance & Daily Work Report", style_sub))
    story.append(Spacer(1, 14 * mm))

    cover_rows = [
        ["Created By", AUTHOR_NAME],
        ["Firm Name", FIRM_NAME],
        ["Date & Time Created", now_str],
        ["Report Period", f"{from_date} to {to_date}"],
        ["Person Filter", person_filter],
        ["Role Filter", role_filter],
        ["Total People", str(len(people_set))],
        ["Total Working Days", str(len(working_days))],
        ["Total Work Entries", str(len(work_rows))],
    ]
    cover_tbl = Table(cover_rows, colWidths=[60 * mm, 110 * mm])
    cover_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2F7")),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor(CLR_NAVY)),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(cover_tbl)
    story.append(PageBreak())

    # --- ATTENDANCE PAGES ---
    story.append(Paragraph("1. Attendance Records", style_h2))
    if att_rows:
        att_data = [["Sl.No", "Name of Attendee", "Date", "Attendance"]]
        for idx, r in enumerate(att_rows, start=1):
            att_data.append([str(idx), Paragraph(r["name"], style_cell), r["date"], r["attendance"]])
        att_tbl = Table(att_data, colWidths=[18 * mm, 82 * mm, 38 * mm, 32 * mm], repeatRows=1)
        att_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(CLR_NAVY)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(att_tbl)
    else:
        story.append(Paragraph("No attendance records found for the selected criteria.", style_sub))

    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph("2. Monthly Attendance Summary", style_h2))
    if monthly_summary:
        sum_data = [["Name", "Month", "Days Present", "Days Absent", "Attendance %"]]
        for s in monthly_summary:
            sum_data.append([
                Paragraph(s["name"], style_cell),
                s["month"],
                str(s["present"]),
                str(s["absent"]),
                f"{s['percentage']}%",
            ])
        sum_tbl = Table(sum_data, colWidths=[66 * mm, 28 * mm, 26 * mm, 26 * mm, 28 * mm], repeatRows=1)
        sum_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(CLR_NAVY)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("ALIGN", (2, 1), (-1, -1), "CENTER"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(sum_tbl)
    else:
        story.append(Paragraph("No monthly summary data available.", style_sub))

    story.append(PageBreak())

    # --- WORK REPORT PAGES ---
    story.append(Paragraph("3. Daily Work Report", style_h2))
    if work_rows:
        grouped = defaultdict(list)
        for w in work_rows:
            key = w["name"] if group_by == "person" else w["date"]
            grouped[key or "Unassigned"].append(w)

        for section_key in sorted(grouped.keys()):
            entries = grouped[section_key]
            total_hrs = round(sum(float(e.get("hours", 0) or 0) for e in entries), 2)
            label_prefix = "Person" if group_by == "person" else "Date"
            story.append(Paragraph(f"{label_prefix}: {section_key}  (Total Hours: {total_hrs})", style_h3))

            w_data = [["Date" if group_by == "person" else "Name", "Client", "Category", "Task", "Time", "Hrs", "Status"]]
            for e in entries:
                first_col = e["date"] if group_by == "person" else e["name"]
                time_rng = f"{e['start_time']}-{e['end_time']}"
                w_data.append([
                    Paragraph(str(first_col), style_cell),
                    Paragraph(e["client"], style_cell),
                    Paragraph(e["category"], style_cell),
                    Paragraph(e["task"], style_cell),
                    Paragraph(time_rng, style_cell),
                    str(e["hours"]),
                    e["status"],
                ])

            w_tbl = Table(
                w_data,
                colWidths=[22 * mm, 28 * mm, 24 * mm, 48 * mm, 22 * mm, 12 * mm, 18 * mm],
                repeatRows=1,
            )
            w_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(CLR_ACCENT)),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(w_tbl)

            # Attach screenshots scaled to fit where they exist
            for e in entries:
                proof_path = e.get("work_proof", "").strip()
                if proof_path and os.path.exists(proof_path) and Image is not None:
                    try:
                        with Image.open(proof_path) as im:
                            iw, ih = im.size
                        max_w = 150 * mm
                        max_h = 85 * mm
                        scale = min(max_w / iw, max_h / ih)
                        story.append(Spacer(1, 3 * mm))
                        story.append(
                            Paragraph(
                                f"<i>Work Proof ({e['date']} - {e['client']} - {e['task'][:40]}):</i>",
                                style_cell,
                            )
                        )
                        story.append(RLImage(proof_path, width=iw * scale, height=ih * scale))
                    except Exception:
                        pass

            story.append(Spacer(1, 5 * mm))
    else:
        story.append(Paragraph("No daily work entries found for the selected criteria.", style_sub))

    doc.build(story, canvasmaker=NumberedCanvas)
    return json_path


def export_report_excel(
    xlsx_path,
    att_rows,
    work_rows,
    from_date,
    to_date,
    person_filter="All",
    role_filter="All",
):
    """Export filtered Attendance, Monthly Summary, and Daily Work to a formatted Excel workbook."""
    wb = openpyxl.Workbook()
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    people_set = sorted({r["name"] for r in att_rows} | {w["name"] for w in work_rows if w["name"]})
    working_days = sorted({r["date"] for r in att_rows if r["date"]} | {w["date"] for w in work_rows if w["date"]})
    monthly_summary = compute_monthly_summary(att_rows)

    header_fill = PatternFill("solid", fgColor="1B365D")
    header_font = Font(bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    def apply_print_footer(ws):
        ws.oddFooter.left.text = f"{APP_TITLE} | {FIRM_NAME}"
        ws.oddFooter.center.text = AUTHOR_NAME
        ws.oddFooter.right.text = "Page &P of &N"

    # 1. Cover Sheet
    ws_cov = wb.active
    ws_cov.title = "Cover"
    ws_cov["A1"] = APP_TITLE
    ws_cov["A1"].font = Font(size=20, bold=True, color="1B365D")
    ws_cov["A2"] = FIRM_NAME
    ws_cov["A2"].font = Font(size=14, bold=True, color="2B6CB0")
    ws_cov["A3"] = f"Created by: {AUTHOR_NAME}"
    ws_cov["A3"].font = Font(size=11, italic=True)

    meta = [
        ("Date & Time Created", now_str),
        ("Report Period", f"{from_date} to {to_date}"),
        ("Person Filter", person_filter),
        ("Role Filter", role_filter),
        ("Total People", len(people_set)),
        ("Total Working Days", len(working_days)),
        ("Total Work Entries", len(work_rows)),
    ]
    for idx, (k, v) in enumerate(meta, start=5):
        c1 = ws_cov.cell(row=idx, column=1, value=k)
        c2 = ws_cov.cell(row=idx, column=2, value=v)
        c1.font = Font(bold=True)
        c1.border = thin_border
        c2.border = thin_border
    ws_cov.column_dimensions["A"].width = 26
    ws_cov.column_dimensions["B"].width = 42
    apply_print_footer(ws_cov)

    # 2. Attendance Sheet
    ws_att = wb.create_sheet("Attendance")
    ws_att.append(ATTENDANCE_HEADERS)
    for idx, r in enumerate(att_rows, start=1):
        ws_att.append([idx, r["name"], r["date"], r["attendance"]])

    # 3. Monthly Summary Sheet
    ws_sum = wb.create_sheet("Monthly Summary")
    ws_sum.append(["Name", "Month", "Days Present", "Days Absent", "Attendance %"])
    for s in monthly_summary:
        ws_sum.append([s["name"], s["month"], s["present"], s["absent"], f"{s['percentage']}%"])

    # 4. Daily Work Sheet
    ws_work = wb.create_sheet("Daily Work")
    ws_work.append(WORK_HEADERS)
    for idx, w in enumerate(work_rows, start=1):
        ws_work.append([
            idx, w["date"], w["name"], w["role"], w["client"], w["category"],
            w["task"], w["start_time"], w["end_time"], w["hours"], w["status"],
            w["remarks"], w.get("work_proof", ""),
        ])

    for ws in (ws_att, ws_sum, ws_work):
        for c in range(1, ws.max_column + 1):
            cell = ws.cell(row=1, column=c)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
        for row in ws.iter_rows(min_row=2, max_row=ws.max_row, max_col=ws.max_column):
            for cell in row:
                cell.border = thin_border
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(max_len + 4, 12), 45)
        apply_print_footer(ws)

    wb.save(xlsx_path)


# ---------------------------------------------------------------------------
# 9. MAIN DESKTOP APPLICATION
# ---------------------------------------------------------------------------
class NundiStaffDeskApp:
    """Main Tkinter GUI application for Nundi & Associates."""

    def __init__(self, root):
        self.root = root
        self.root.title(WINDOW_TITLE)
        self.root.geometry("1260x780")
        self.root.minsize(1060, 660)
        self.root.configure(bg=CLR_BG)

        self.settings = load_settings()
        self.data_manager = ExcelDataManager(self.settings.get("last_excel_path") or None)
        self.attendance_rows = []
        self.work_rows = []
        self.last_mtime = None
        self.last_file_size = None

        self.idle_monitor = IdleMonitor()
        self.var_work_proof_enabled = tk.BooleanVar(value=self.settings.get("work_proof_enabled", True))
        self.var_idle_enabled = tk.BooleanVar(value=self.settings.get("idle_monitor_enabled", True))

        self.selected_att_index = None
        self.selected_work_index = None
        self.current_work_proof_path = ""

        self._configure_styles()
        self._build_header()
        self._build_notebook()
        self._build_footer()

        # Start idle monitor if enabled
        if self.var_idle_enabled.get():
            self.idle_monitor.start()

        # Load last Excel file if available
        last_path = self.settings.get("last_excel_path", "")
        if last_path and os.path.exists(last_path):
            self.load_excel_file(last_path, silent=True)

        # Start background file-watch & idle-time UI loops
        self.root.after(2000, self._watch_excel_file)
        self.root.after(1000, self._update_idle_label)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _configure_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("TNotebook", background=CLR_BG, borderwidth=0)
        style.configure("TNotebook.Tab", font=("Segoe UI", 10, "bold"), padding=(14, 7))
        style.configure("Treeview", font=("Segoe UI", 9), rowheight=25, background="white", fieldbackground="white")
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"), background=CLR_NAVY, foreground="white")
        style.map("Treeview.Heading", background=[("active", CLR_NAVY_DARK)])

    # -----------------------------------------------------------------------
    # HEADER & FOOTER
    # -----------------------------------------------------------------------
    def _build_header(self):
        header = tk.Frame(self.root, bg=CLR_NAVY, padx=16, pady=10)
        header.pack(fill="x")

        left = tk.Frame(header, bg=CLR_NAVY)
        left.pack(side="left", fill="y")
        tk.Label(
            left, text=f"{APP_TITLE}  —  {FIRM_NAME}", font=("Segoe UI", 15, "bold"), bg=CLR_NAVY, fg="white"
        ).pack(anchor="w")
        tk.Label(
            left,
            text=f"{AUTHOR_NAME}  |  Office Attendance & Daily Work Management",
            font=("Segoe UI", 9),
            bg=CLR_NAVY,
            fg="#CBD5E1",
        ).pack(anchor="w")

        right = tk.Frame(header, bg=CLR_NAVY)
        right.pack(side="right", fill="y")

        btn_row = tk.Frame(right, bg=CLR_NAVY)
        btn_row.pack(anchor="e")
        tk.Button(
            btn_row,
            text="Upload / Select Excel File",
            command=self._select_excel_file,
            bg=CLR_ACCENT,
            fg="white",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=12,
            pady=5,
        ).pack(side="left", padx=4)

        tk.Button(
            btn_row,
            text="New Excel Template",
            command=self._create_new_excel_file,
            bg="#334155",
            fg="white",
            font=("Segoe UI", 9),
            relief="flat",
            padx=10,
            pady=5,
        ).pack(side="left", padx=4)

        tk.Button(
            btn_row,
            text="↻ Refresh",
            command=self._manual_refresh,
            bg="#0F766E",
            fg="white",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=10,
            pady=5,
        ).pack(side="left", padx=4)

        self.lbl_file = tk.Label(
            right, text="No Excel file selected", font=("Segoe UI", 8), bg=CLR_NAVY, fg="#E2E8F0"
        )
        self.lbl_file.pack(anchor="e", pady=(4, 0))

    def _build_footer(self):
        footer = tk.Frame(self.root, bg=CLR_NAVY_DARK, padx=14, pady=6)
        footer.pack(fill="x", side="bottom")

        self.lbl_status = tk.Label(
            footer,
            text=f"{APP_TITLE} | {FIRM_NAME} | {AUTHOR_NAME}",
            font=("Segoe UI", 8),
            bg=CLR_NAVY_DARK,
            fg="#CBD5E1",
        )
        self.lbl_status.pack(side="left")

        right_f = tk.Frame(footer, bg=CLR_NAVY_DARK)
        right_f.pack(side="right")

        self.lbl_idle = tk.Label(
            right_f, text="Idle: 00m 00s", font=("Segoe UI", 8, "bold"), bg=CLR_NAVY_DARK, fg="#93C5FD"
        )
        self.lbl_idle.pack(side="left", padx=(0, 14))

        tk.Checkbutton(
            right_f,
            text="Idle Check",
            variable=self.var_idle_enabled,
            command=self._toggle_idle_monitor,
            bg=CLR_NAVY_DARK,
            fg="white",
            selectcolor=CLR_NAVY,
            activebackground=CLR_NAVY_DARK,
            activeforeground="white",
            font=("Segoe UI", 8),
        ).pack(side="left", padx=4)

        tk.Checkbutton(
            right_f,
            text="Work Proof (Screenshot)",
            variable=self.var_work_proof_enabled,
            command=self._toggle_work_proof,
            bg=CLR_NAVY_DARK,
            fg="white",
            selectcolor=CLR_NAVY,
            activebackground=CLR_NAVY_DARK,
            activeforeground="white",
            font=("Segoe UI", 8),
        ).pack(side="left", padx=4)

    # -----------------------------------------------------------------------
    # NOTEBOOK TABS
    # -----------------------------------------------------------------------
    def _build_notebook(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=8)

        self.tab_att = tk.Frame(self.notebook, bg=CLR_BG)
        self.tab_work = tk.Frame(self.notebook, bg=CLR_BG)
        self.tab_export = tk.Frame(self.notebook, bg=CLR_BG)

        self.notebook.add(self.tab_att, text="  1. Attendance  ")
        self.notebook.add(self.tab_work, text="  2. Daily Work Tracker  ")
        self.notebook.add(self.tab_export, text="  3. Save / Export Reports  ")

        self._build_attendance_tab()
        self._build_work_tab()
        self._build_export_tab()

    # -----------------------------------------------------------------------
    # TAB 1: ATTENDANCE
    # -----------------------------------------------------------------------
    def _build_attendance_tab(self):
        top_bar = tk.Frame(self.tab_att, bg=CLR_CARD, padx=12, pady=10, highlightbackground=CLR_BORDER, highlightthickness=1)
        top_bar.pack(fill="x", pady=(4, 8))

        tk.Label(top_bar, text="Date:", font=("Segoe UI", 9, "bold"), bg=CLR_CARD).pack(side="left")
        self.var_att_date = tk.StringVar(value=datetime.date.today().strftime("%Y-%m-%d"))
        self.var_att_all_dates = tk.BooleanVar(value=False)
        ent_date = ttk.Entry(top_bar, textvariable=self.var_att_date, width=12)
        ent_date.pack(side="left", padx=4)
        self.var_att_date.trace_add("write", lambda *_: self.refresh_attendance_views())

        tk.Button(
            top_bar, text="📅", command=lambda: DatePickerPopup(self.root, self.var_att_date.get(), self._set_att_date),
            bg=CLR_BG, relief="flat", padx=6
        ).pack(side="left", padx=2)
        tk.Button(top_bar, text="◀ Prev", command=lambda: self._shift_att_date(-1), bg=CLR_BG, relief="flat").pack(side="left", padx=2)
        tk.Button(top_bar, text="Today", command=lambda: self._set_att_date(datetime.date.today().strftime("%Y-%m-%d")), bg=CLR_NAVY, fg="white", relief="flat", padx=8).pack(side="left", padx=2)
        tk.Button(top_bar, text="Next ▶", command=lambda: self._shift_att_date(1), bg=CLR_BG, relief="flat").pack(side="left", padx=2)
        tk.Checkbutton(
            top_bar, text="All Dates", variable=self.var_att_all_dates, command=self.refresh_attendance_views, bg=CLR_CARD
        ).pack(side="left", padx=(6, 2))

        tk.Label(top_bar, text="   Search Name:", font=("Segoe UI", 9, "bold"), bg=CLR_CARD).pack(side="left", padx=(14, 4))
        self.var_att_search = tk.StringVar()
        self.var_att_search.trace_add("write", lambda *_: self.refresh_attendance_views())
        ttk.Entry(top_bar, textvariable=self.var_att_search, width=22).pack(side="left", padx=4)

        self.lbl_att_counts = tk.Label(
            top_bar, text="Present: 0 | Absent: 0 | Total: 0", font=("Segoe UI", 9, "bold"), bg=CLR_CARD, fg=CLR_NAVY
        )
        self.lbl_att_counts.pack(side="right")

        # Main split: Daily list (left) + Monthly Summary (right)
        mid = tk.Frame(self.tab_att, bg=CLR_BG)
        mid.pack(fill="both", expand=True)

        # Left: Daily Attendance Table
        left_card = tk.Frame(mid, bg=CLR_CARD, padx=10, pady=10, highlightbackground=CLR_BORDER, highlightthickness=1)
        left_card.pack(side="left", fill="both", expand=True, padx=(0, 6))
        tk.Label(left_card, text="Selected Date Attendance", font=("Segoe UI", 10, "bold"), bg=CLR_CARD, fg=CLR_NAVY).pack(anchor="w", pady=(0, 6))

        cols_att = ("sl_no", "name", "date", "attendance")
        self.tree_att = ttk.Treeview(left_card, columns=cols_att, show="headings", selectmode="browse")
        for col, title, w in [
            ("sl_no", "Sl.No", 55),
            ("name", "Name of Attendee", 220),
            ("date", "Date", 100),
            ("attendance", "Attendance", 95),
        ]:
            self.tree_att.heading(col, text=title)
            self.tree_att.column(col, width=w, anchor="center" if col != "name" else "w")
        self.tree_att.tag_configure("present", background=CLR_GREEN_BG, foreground=CLR_GREEN_FG)
        self.tree_att.tag_configure("absent", background=CLR_RED_BG, foreground=CLR_RED_FG)
        self.tree_att.bind("<<TreeviewSelect>>", self._on_att_select)

        sb_att = ttk.Scrollbar(left_card, orient="vertical", command=self.tree_att.yview)
        self.tree_att.configure(yscrollcommand=sb_att.set)
        self.tree_att.pack(side="left", fill="both", expand=True)
        sb_att.pack(side="right", fill="y")

        # Right: Monthly Summary Table
        right_card = tk.Frame(mid, bg=CLR_CARD, padx=10, pady=10, highlightbackground=CLR_BORDER, highlightthickness=1)
        right_card.pack(side="right", fill="both", expand=True, padx=(6, 0))
        self.lbl_month_title = tk.Label(right_card, text="Monthly Summary", font=("Segoe UI", 10, "bold"), bg=CLR_CARD, fg=CLR_NAVY)
        self.lbl_month_title.pack(anchor="w", pady=(0, 6))

        cols_sum = ("name", "present", "absent", "pct")
        self.tree_att_sum = ttk.Treeview(right_card, columns=cols_sum, show="headings")
        for col, title, w in [
            ("name", "Name", 180),
            ("present", "Days Present", 95),
            ("absent", "Days Absent", 95),
            ("pct", "Attendance %", 100),
        ]:
            self.tree_att_sum.heading(col, text=title)
            self.tree_att_sum.column(col, width=w, anchor="center" if col != "name" else "w")
        sb_sum = ttk.Scrollbar(right_card, orient="vertical", command=self.tree_att_sum.yview)
        self.tree_att_sum.configure(yscrollcommand=sb_sum.set)
        self.tree_att_sum.pack(side="left", fill="both", expand=True)
        sb_sum.pack(side="right", fill="y")

        # Bottom Add / Edit Attendance Form
        form = tk.Frame(self.tab_att, bg=CLR_CARD, padx=12, pady=10, highlightbackground=CLR_BORDER, highlightthickness=1)
        form.pack(fill="x", pady=(8, 0))

        tk.Label(form, text="Add / Edit Entry:", font=("Segoe UI", 9, "bold"), bg=CLR_CARD, fg=CLR_NAVY).pack(side="left", padx=(0, 10))
        tk.Label(form, text="Name:", bg=CLR_CARD).pack(side="left")
        self.var_att_name_in = tk.StringVar()
        ttk.Entry(form, textvariable=self.var_att_name_in, width=26).pack(side="left", padx=4)

        tk.Label(form, text="Date:", bg=CLR_CARD).pack(side="left", padx=(8, 0))
        self.var_att_date_in = tk.StringVar(value=datetime.date.today().strftime("%Y-%m-%d"))
        ttk.Entry(form, textvariable=self.var_att_date_in, width=12).pack(side="left", padx=4)

        tk.Label(form, text="Attendance:", bg=CLR_CARD).pack(side="left", padx=(8, 0))
        self.var_att_status_in = tk.StringVar(value="Yes")
        ttk.Combobox(form, textvariable=self.var_att_status_in, values=ATTENDANCE_VALUES, width=8, state="readonly").pack(side="left", padx=4)

        tk.Button(form, text="Add Entry", command=self._add_attendance, bg=CLR_NAVY, fg="white", relief="flat", padx=10, pady=4).pack(side="left", padx=6)
        tk.Button(form, text="Update Selected", command=self._update_attendance, bg=CLR_ACCENT, fg="white", relief="flat", padx=10, pady=4).pack(side="left", padx=4)
        tk.Button(form, text="Clear", command=self._clear_att_form, bg=CLR_BG, relief="flat", padx=8, pady=4).pack(side="left", padx=4)

    # -----------------------------------------------------------------------
    # TAB 2: DAILY WORK TRACKER
    # -----------------------------------------------------------------------
    def _build_work_tab(self):
        # Filter Bar
        fbar = tk.Frame(self.tab_work, bg=CLR_CARD, padx=10, pady=8, highlightbackground=CLR_BORDER, highlightthickness=1)
        fbar.pack(fill="x", pady=(4, 6))

        tk.Label(fbar, text="Date:", font=("Segoe UI", 8, "bold"), bg=CLR_CARD).pack(side="left")
        self.var_wf_date = tk.StringVar(value="")
        ttk.Entry(fbar, textvariable=self.var_wf_date, width=11).pack(side="left", padx=3)
        tk.Button(
            fbar, text="📅", command=lambda: DatePickerPopup(self.root, self.var_wf_date.get(), lambda d: self.var_wf_date.set(d)),
            bg=CLR_BG, relief="flat", padx=4
        ).pack(side="left")
        tk.Button(fbar, text="All", command=lambda: self.var_wf_date.set(""), bg=CLR_BG, relief="flat", padx=5).pack(side="left", padx=2)

        tk.Label(fbar, text="Person:", font=("Segoe UI", 8, "bold"), bg=CLR_CARD).pack(side="left", padx=(8, 2))
        self.var_wf_person = tk.StringVar(value="All")
        self.cmb_wf_person = ttk.Combobox(fbar, textvariable=self.var_wf_person, values=["All"], width=15, state="readonly")
        self.cmb_wf_person.pack(side="left", padx=2)

        tk.Label(fbar, text="Role:", font=("Segoe UI", 8, "bold"), bg=CLR_CARD).pack(side="left", padx=(8, 2))
        self.var_wf_role = tk.StringVar(value="All")
        ttk.Combobox(fbar, textvariable=self.var_wf_role, values=["All"] + ROLES, width=10, state="readonly").pack(side="left", padx=2)

        tk.Label(fbar, text="Client:", font=("Segoe UI", 8, "bold"), bg=CLR_CARD).pack(side="left", padx=(8, 2))
        self.var_wf_client = tk.StringVar()
        ttk.Entry(fbar, textvariable=self.var_wf_client, width=14).pack(side="left", padx=2)

        tk.Label(fbar, text="Status:", font=("Segoe UI", 8, "bold"), bg=CLR_CARD).pack(side="left", padx=(8, 2))
        self.var_wf_status = tk.StringVar(value="All")
        ttk.Combobox(fbar, textvariable=self.var_wf_status, values=["All"] + WORK_STATUSES, width=11, state="readonly").pack(side="left", padx=2)

        for var in (self.var_wf_date, self.var_wf_person, self.var_wf_role, self.var_wf_client, self.var_wf_status):
            var.trace_add("write", lambda *_: self.refresh_work_views())

        self.lbl_work_totals = tk.Label(fbar, text="Total Hours: 0.0", font=("Segoe UI", 9, "bold"), bg=CLR_CARD, fg=CLR_NAVY)
        self.lbl_work_totals.pack(side="right", padx=6)

        # Work Table + Per-Person Daily Hours Summary
        mid = tk.Frame(self.tab_work, bg=CLR_BG)
        mid.pack(fill="both", expand=True)

        table_card = tk.Frame(mid, bg=CLR_CARD, padx=8, pady=8, highlightbackground=CLR_BORDER, highlightthickness=1)
        table_card.pack(side="left", fill="both", expand=True, padx=(0, 6))

        cols_w = ("sl_no", "date", "name", "role", "client", "category", "task", "start", "end", "hours", "status", "proof")
        self.tree_work = ttk.Treeview(table_card, columns=cols_w, show="headings", selectmode="browse")
        col_specs = [
            ("sl_no", "Sl", 36),
            ("date", "Date", 82),
            ("name", "Name", 115),
            ("role", "Role", 72),
            ("client", "Client Name", 120),
            ("category", "Category", 95),
            ("task", "Task Description", 180),
            ("start", "Start", 55),
            ("end", "End", 55),
            ("hours", "Hrs", 45),
            ("status", "Status", 78),
            ("proof", "Proof", 50),
        ]
        for c, t, w in col_specs:
            self.tree_work.heading(c, text=t)
            self.tree_work.column(c, width=w, anchor="center" if c in ("sl_no", "date", "start", "end", "hours", "status", "proof") else "w")

        self.tree_work.tag_configure("pending", background=CLR_AMBER_BG, foreground=CLR_AMBER_FG)
        self.tree_work.tag_configure("done", background=CLR_GREEN_BG, foreground=CLR_GREEN_FG)
        self.tree_work.bind("<<TreeviewSelect>>", self._on_work_select)

        sb_w = ttk.Scrollbar(table_card, orient="vertical", command=self.tree_work.yview)
        self.tree_work.configure(yscrollcommand=sb_w.set)
        self.tree_work.pack(side="left", fill="both", expand=True)
        sb_w.pack(side="right", fill="y")

        # Right side mini-panel: Total Hours per Person per Day
        hrs_card = tk.Frame(mid, bg=CLR_CARD, padx=8, pady=8, width=250, highlightbackground=CLR_BORDER, highlightthickness=1)
        hrs_card.pack(side="right", fill="y")
        hrs_card.pack_propagate(False)
        tk.Label(hrs_card, text="Hours / Person / Day", font=("Segoe UI", 9, "bold"), bg=CLR_CARD, fg=CLR_NAVY).pack(anchor="w", pady=(0, 6))

        self.tree_hrs = ttk.Treeview(hrs_card, columns=("date", "name", "hrs"), show="headings")
        self.tree_hrs.heading("date", text="Date")
        self.tree_hrs.heading("name", text="Name")
        self.tree_hrs.heading("hrs", text="Hrs")
        self.tree_hrs.column("date", width=76, anchor="center")
        self.tree_hrs.column("name", width=105, anchor="w")
        self.tree_hrs.column("hrs", width=45, anchor="center")
        self.tree_hrs.pack(fill="both", expand=True)

        # Bottom Add / Edit Work Form
        wform = tk.Frame(self.tab_work, bg=CLR_CARD, padx=10, pady=8, highlightbackground=CLR_BORDER, highlightthickness=1)
        wform.pack(fill="x", pady=(6, 0))

        self.var_w_date = tk.StringVar(value=datetime.date.today().strftime("%Y-%m-%d"))
        self.var_w_name = tk.StringVar()
        self.var_w_role = tk.StringVar(value="Staff")
        self.var_w_client = tk.StringVar()
        self.var_w_cat = tk.StringVar(value="Audit")
        self.var_w_task = tk.StringVar()
        self.var_w_start = tk.StringVar(value="10:00")
        self.var_w_end = tk.StringVar(value="18:00")
        self.var_w_hrs = tk.StringVar(value="8.0")
        self.var_w_status = tk.StringVar(value="Pending")
        self.var_w_remarks = tk.StringVar()
        self.var_w_proof = tk.StringVar(value="")

        self.var_w_start.trace_add("write", lambda *_: self._auto_calc_hours())
        self.var_w_end.trace_add("write", lambda *_: self._auto_calc_hours())

        r1 = tk.Frame(wform, bg=CLR_CARD)
        r1.pack(fill="x", pady=2)
        tk.Label(r1, text="Date:", bg=CLR_CARD).pack(side="left")
        ttk.Entry(r1, textvariable=self.var_w_date, width=11).pack(side="left", padx=3)
        tk.Label(r1, text="Name:", bg=CLR_CARD).pack(side="left", padx=(6, 0))
        ttk.Entry(r1, textvariable=self.var_w_name, width=18).pack(side="left", padx=3)
        tk.Label(r1, text="Role:", bg=CLR_CARD).pack(side="left", padx=(6, 0))
        ttk.Combobox(r1, textvariable=self.var_w_role, values=ROLES, width=10, state="readonly").pack(side="left", padx=3)
        tk.Label(r1, text="Client:", bg=CLR_CARD).pack(side="left", padx=(6, 0))
        ttk.Entry(r1, textvariable=self.var_w_client, width=20).pack(side="left", padx=3)
        tk.Label(r1, text="Category:", bg=CLR_CARD).pack(side="left", padx=(6, 0))
        ttk.Combobox(r1, textvariable=self.var_w_cat, values=WORK_CATEGORIES, width=15, state="readonly").pack(side="left", padx=3)
        tk.Label(r1, text="Status:", bg=CLR_CARD).pack(side="left", padx=(6, 0))
        ttk.Combobox(r1, textvariable=self.var_w_status, values=WORK_STATUSES, width=11, state="readonly").pack(side="left", padx=3)

        r2 = tk.Frame(wform, bg=CLR_CARD)
        r2.pack(fill="x", pady=4)
        tk.Label(r2, text="Task:", bg=CLR_CARD).pack(side="left")
        ttk.Entry(r2, textvariable=self.var_w_task, width=32).pack(side="left", padx=3)
        tk.Label(r2, text="Start (HH:MM):", bg=CLR_CARD).pack(side="left", padx=(6, 0))
        ttk.Entry(r2, textvariable=self.var_w_start, width=7).pack(side="left", padx=3)
        tk.Label(r2, text="End:", bg=CLR_CARD).pack(side="left", padx=(4, 0))
        ttk.Entry(r2, textvariable=self.var_w_end, width=7).pack(side="left", padx=3)
        tk.Label(r2, text="Hours:", bg=CLR_CARD).pack(side="left", padx=(4, 0))
        ttk.Entry(r2, textvariable=self.var_w_hrs, width=6, state="readonly").pack(side="left", padx=3)
        tk.Label(r2, text="Remarks:", bg=CLR_CARD).pack(side="left", padx=(6, 0))
        ttk.Entry(r2, textvariable=self.var_w_remarks, width=20).pack(side="left", padx=3)

        r3 = tk.Frame(wform, bg=CLR_CARD)
        r3.pack(fill="x", pady=(4, 0))
        tk.Button(r3, text="Add Work Entry", command=self._add_work_entry, bg=CLR_NAVY, fg="white", relief="flat", padx=10, pady=4).pack(side="left", padx=3)
        tk.Button(r3, text="Update Selected", command=self._update_work_entry, bg=CLR_ACCENT, fg="white", relief="flat", padx=10, pady=4).pack(side="left", padx=3)
        tk.Button(r3, text="Delete Selected", command=self._delete_work_entry, bg="#DC2626", fg="white", relief="flat", padx=10, pady=4).pack(side="left", padx=3)
        tk.Button(r3, text="Clear Form", command=self._clear_work_form, bg=CLR_BG, relief="flat", padx=8, pady=4).pack(side="left", padx=3)

        self.btn_work_proof = tk.Button(
            r3, text="📷 Work Proof (Screenshot)", command=self._capture_work_proof, bg="#7C3AED", fg="white", relief="flat", padx=10, pady=4
        )
        self.btn_work_proof.pack(side="right", padx=4)
        self.lbl_proof_file = tk.Label(r3, textvariable=self.var_w_proof, font=("Segoe UI", 8), bg=CLR_CARD, fg=CLR_MUTED)
        self.lbl_proof_file.pack(side="right", padx=6)

    # -----------------------------------------------------------------------
    # TAB 3: EXPORT
    # -----------------------------------------------------------------------
    def _build_export_tab(self):
        card = tk.Frame(self.tab_export, bg=CLR_CARD, padx=24, pady=24, highlightbackground=CLR_BORDER, highlightthickness=1)
        card.pack(padx=40, pady=30, fill="x")

        tk.Label(card, text="Export Attendance & Daily Work Reports", font=("Segoe UI", 14, "bold"), bg=CLR_CARD, fg=CLR_NAVY).grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 4)
        )
        tk.Label(
            card,
            text=f"Cover Page & Footer Branding: {APP_TITLE} | {FIRM_NAME} | {AUTHOR_NAME}",
            font=("Segoe UI", 9),
            bg=CLR_CARD,
            fg=CLR_MUTED,
        ).grid(row=1, column=0, columnspan=4, sticky="w", pady=(0, 16))

        today = datetime.date.today()
        month_start = today.replace(day=1).strftime("%Y-%m-%d")
        today_s = today.strftime("%Y-%m-%d")

        self.var_exp_from = tk.StringVar(value=month_start)
        self.var_exp_to = tk.StringVar(value=today_s)
        self.var_exp_person = tk.StringVar(value="All")
        self.var_exp_role = tk.StringVar(value="All")
        self.var_exp_group = tk.StringVar(value="person")

        tk.Label(card, text="From Date (YYYY-MM-DD):", font=("Segoe UI", 9, "bold"), bg=CLR_CARD).grid(row=2, column=0, sticky="w", pady=6)
        ttk.Entry(card, textvariable=self.var_exp_from, width=16).grid(row=2, column=1, sticky="w", padx=8)
        tk.Button(card, text="📅", command=lambda: DatePickerPopup(self.root, self.var_exp_from.get(), self.var_exp_from.set), bg=CLR_BG, relief="flat").grid(row=2, column=2, sticky="w")

        tk.Label(card, text="To Date (YYYY-MM-DD):", font=("Segoe UI", 9, "bold"), bg=CLR_CARD).grid(row=3, column=0, sticky="w", pady=6)
        ttk.Entry(card, textvariable=self.var_exp_to, width=16).grid(row=3, column=1, sticky="w", padx=8)
        tk.Button(card, text="📅", command=lambda: DatePickerPopup(self.root, self.var_exp_to.get(), self.var_exp_to.set), bg=CLR_BG, relief="flat").grid(row=3, column=2, sticky="w")

        tk.Label(card, text="Filter by Person:", font=("Segoe UI", 9, "bold"), bg=CLR_CARD).grid(row=4, column=0, sticky="w", pady=6)
        self.cmb_exp_person = ttk.Combobox(card, textvariable=self.var_exp_person, values=["All"], width=24, state="readonly")
        self.cmb_exp_person.grid(row=4, column=1, columnspan=2, sticky="w", padx=8)

        tk.Label(card, text="Filter by Role:", font=("Segoe UI", 9, "bold"), bg=CLR_CARD).grid(row=5, column=0, sticky="w", pady=6)
        ttk.Combobox(card, textvariable=self.var_exp_role, values=["All"] + ROLES, width=24, state="readonly").grid(row=5, column=1, columnspan=2, sticky="w", padx=8)

        tk.Label(card, text="Work Report Grouping:", font=("Segoe UI", 9, "bold"), bg=CLR_CARD).grid(row=6, column=0, sticky="w", pady=6)
        grp_f = tk.Frame(card, bg=CLR_CARD)
        grp_f.grid(row=6, column=1, columnspan=2, sticky="w", padx=8)
        tk.Radiobutton(grp_f, text="By Person", variable=self.var_exp_group, value="person", bg=CLR_CARD).pack(side="left", padx=(0, 12))
        tk.Radiobutton(grp_f, text="By Day", variable=self.var_exp_group, value="day", bg=CLR_CARD).pack(side="left")

        btns = tk.Frame(card, bg=CLR_CARD)
        btns.grid(row=7, column=0, columnspan=4, sticky="w", pady=(20, 0))
        tk.Button(
            btns,
            text="📄 Save as PDF (+ report_data.json)",
            command=self._export_pdf,
            bg=CLR_NAVY,
            fg="white",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=16,
            pady=8,
        ).pack(side="left", padx=(0, 12))
        tk.Button(
            btns,
            text="📊 Save as Excel (.xlsx)",
            command=self._export_excel,
            bg="#0F766E",
            fg="white",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=16,
            pady=8,
        ).pack(side="left")

    # -----------------------------------------------------------------------
    # FILE LOADING, WATCHING & SAVING
    # -----------------------------------------------------------------------
    def _select_excel_file(self):
        path = filedialog.askopenfilename(
            title="Select Attendance & Work Excel File",
            filetypes=[("Excel Files", "*.xlsx"), ("All Files", "*.*")],
        )
        if path:
            self.load_excel_file(path)

    def _create_new_excel_file(self):
        path = filedialog.asksaveasfilename(
            title="Create New Nundi Staff Desk Excel File",
            defaultextension=".xlsx",
            initialfile="Nundi_Staff_Desk_Data.xlsx",
            filetypes=[("Excel Files", "*.xlsx")],
        )
        if not path:
            return
        try:
            ExcelDataManager.create_new_workbook(path)
            self.load_excel_file(path)
            messagebox.showinfo(APP_TITLE, f"Created new Excel workbook:\n{path}")
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Could not create Excel file:\n{exc}")

    def load_excel_file(self, filepath, silent=False):
        try:
            self.selected_att_index = None
            self.selected_work_index = None
            self.data_manager.set_file(filepath)
            att, work, created_work = self.data_manager.load_all()
            self.attendance_rows = att
            self.work_rows = work
            self.last_mtime = os.path.getmtime(filepath)
            self.last_file_size = os.path.getsize(filepath)

            self.settings["last_excel_path"] = str(filepath)
            save_settings(self.settings)

            self.lbl_file.config(text=f"File: {filepath}")
            self._update_person_dropdowns()
            self.refresh_attendance_views()
            self.refresh_work_views()

            msg = f"Loaded {len(att)} attendance & {len(work)} work entries."
            if created_work:
                msg += " (Created 'Daily Work' sheet.)"
            self._set_status(msg)
        except PermissionError:
            if not silent:
                messagebox.showwarning(
                    APP_TITLE,
                    "The Excel file is currently locked by another program.\nPlease save/close it in Excel and click Refresh.",
                )
        except Exception as exc:
            if not silent:
                messagebox.showerror(APP_TITLE, f"Failed to load Excel file:\n{exc}")

    def _manual_refresh(self):
        if not self.data_manager.filepath:
            messagebox.showinfo(APP_TITLE, "Please select an Excel file first.")
            return
        self.load_excel_file(str(self.data_manager.filepath))

    def _watch_excel_file(self):
        """Poll file modification time every 2 seconds and auto-reload on external changes."""
        fp = self.data_manager.filepath
        if fp and fp.exists():
            try:
                mtime = os.path.getmtime(fp)
                size = os.path.getsize(fp)
                if self.last_mtime is not None and (mtime != self.last_mtime or size != self.last_file_size):
                    self.load_excel_file(str(fp), silent=True)
                    self._set_status(f"Auto-reloaded changes from {fp.name} at {datetime.datetime.now().strftime('%H:%M:%S')}")
            except Exception:
                pass
        self.root.after(2000, self._watch_excel_file)

    def _save_attendance_to_excel(self):
        if not self.data_manager.filepath:
            messagebox.showwarning(APP_TITLE, "Please select or create an Excel file first.")
            return False
        try:
            self.data_manager.save_attendance(self.attendance_rows)
            self.last_mtime = os.path.getmtime(self.data_manager.filepath)
            self.last_file_size = os.path.getsize(self.data_manager.filepath)
            return True
        except PermissionError:
            messagebox.showerror(
                APP_TITLE,
                "Cannot save because the Excel file is open in another program (like Microsoft Excel).\n"
                "Please close the file in Excel and try again.",
            )
            return False
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Error saving attendance:\n{exc}")
            return False

    def _save_work_to_excel(self):
        if not self.data_manager.filepath:
            messagebox.showwarning(APP_TITLE, "Please select or create an Excel file first.")
            return False
        try:
            self.data_manager.save_daily_work(self.work_rows)
            self.last_mtime = os.path.getmtime(self.data_manager.filepath)
            self.last_file_size = os.path.getsize(self.data_manager.filepath)
            return True
        except PermissionError:
            messagebox.showerror(
                APP_TITLE,
                "Cannot save because the Excel file is open in another program (like Microsoft Excel).\n"
                "Please close the file in Excel and try again.",
            )
            return False
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Error saving daily work:\n{exc}")
            return False

    # -----------------------------------------------------------------------
    # ATTENDANCE ACTIONS & VIEWS
    # -----------------------------------------------------------------------
    def _set_att_date(self, date_str):
        self.var_att_all_dates.set(False)
        self.var_att_date.set(date_str)
        self.var_att_date_in.set(date_str)
        self.refresh_attendance_views()

    def _shift_att_date(self, delta_days):
        self.var_att_all_dates.set(False)
        d = parse_date_flexible(self.var_att_date.get()) or datetime.date.today()
        self._set_att_date((d + datetime.timedelta(days=delta_days)).strftime("%Y-%m-%d"))

    def refresh_attendance_views(self):
        for item in self.tree_att.get_children():
            self.tree_att.delete(item)
        for item in self.tree_att_sum.get_children():
            self.tree_att_sum.delete(item)

        show_all = self.var_att_all_dates.get()
        target_date = format_date_iso(self.var_att_date.get())
        search = self.var_att_search.get().strip().lower()

        present_cnt = 0
        absent_cnt = 0
        for idx, row in enumerate(self.attendance_rows):
            if not show_all and target_date and row["date"] != target_date:
                continue
            if search and search not in row["name"].lower():
                continue
            tag = "present" if row["attendance"] == "Yes" else "absent"
            if row["attendance"] == "Yes":
                present_cnt += 1
            else:
                absent_cnt += 1
            self.tree_att.insert(
                "",
                "end",
                iid=str(idx),
                values=(row["sl_no"], row["name"], row["date"], row["attendance"]),
                tags=(tag,),
            )

        self.lbl_att_counts.config(
            text=f"Present: {present_cnt}  |  Absent: {absent_cnt}  |  Total: {present_cnt + absent_cnt}"
        )

        target_ym = target_date[:7] if len(target_date) >= 7 else datetime.date.today().strftime("%Y-%m")
        self.lbl_month_title.config(text=f"Monthly Summary ({target_ym})")
        summary = compute_monthly_summary(self.attendance_rows, target_month=target_ym)
        for s in summary:
            if search and search not in s["name"].lower():
                continue
            self.tree_att_sum.insert(
                "", "end", values=(s["name"], s["present"], s["absent"], f"{s['percentage']}%")
            )

    def _on_att_select(self, _event):
        sel = self.tree_att.selection()
        if not sel:
            return
        idx = int(sel[0])
        self.selected_att_index = idx
        row = self.attendance_rows[idx]
        self.var_att_name_in.set(row["name"])
        self.var_att_date_in.set(row["date"])
        self.var_att_status_in.set(row["attendance"])

    def _add_attendance(self):
        name = self.var_att_name_in.get().strip()
        date_s = format_date_iso(self.var_att_date_in.get())
        status = self.var_att_status_in.get()
        if not name or not parse_date_flexible(date_s):
            messagebox.showwarning(APP_TITLE, "Please enter a valid Name and Date (YYYY-MM-DD).")
            return
        self.attendance_rows.append({
            "sl_no": len(self.attendance_rows) + 1,
            "name": name,
            "date": date_s,
            "attendance": normalize_attendance(status),
        })
        if self._save_attendance_to_excel():
            self._update_person_dropdowns()
            self.refresh_attendance_views()
            self._clear_att_form()
            self._set_status(f"Added attendance for {name} ({date_s}).")

    def _update_attendance(self):
        if self.selected_att_index is None or self.selected_att_index >= len(self.attendance_rows):
            messagebox.showinfo(APP_TITLE, "Select an attendance row in the table first.")
            return
        name = self.var_att_name_in.get().strip()
        date_s = format_date_iso(self.var_att_date_in.get())
        status = self.var_att_status_in.get()
        if not name or not parse_date_flexible(date_s):
            messagebox.showwarning(APP_TITLE, "Please enter a valid Name and Date (YYYY-MM-DD).")
            return
        self.attendance_rows[self.selected_att_index].update({
            "name": name,
            "date": date_s,
            "attendance": normalize_attendance(status),
        })
        if self._save_attendance_to_excel():
            self._update_person_dropdowns()
            self.refresh_attendance_views()
            self._set_status(f"Updated attendance for {name} ({date_s}).")

    def _clear_att_form(self):
        self.selected_att_index = None
        self.var_att_name_in.set("")
        self.var_att_date_in.set(self.var_att_date.get())
        self.var_att_status_in.set("Yes")

    # -----------------------------------------------------------------------
    # DAILY WORK ACTIONS & VIEWS
    # -----------------------------------------------------------------------
    def _auto_calc_hours(self):
        hrs = calculate_hours(self.var_w_start.get(), self.var_w_end.get())
        self.var_w_hrs.set(str(hrs))

    def _update_person_dropdowns(self):
        names = sorted({r["name"] for r in self.attendance_rows if r["name"]} | {w["name"] for w in self.work_rows if w["name"]})
        vals = ["All"] + names
        self.cmb_wf_person["values"] = vals
        self.cmb_exp_person["values"] = vals

    def refresh_work_views(self):
        for item in self.tree_work.get_children():
            self.tree_work.delete(item)
        for item in self.tree_hrs.get_children():
            self.tree_hrs.delete(item)

        f_date = format_date_iso(self.var_wf_date.get()) if self.var_wf_date.get().strip() else ""
        f_person = self.var_wf_person.get()
        f_role = self.var_wf_role.get()
        f_client = self.var_wf_client.get().strip().lower()
        f_status = self.var_wf_status.get()

        total_hours = 0.0
        hrs_per_person_day = defaultdict(float)

        for idx, w in enumerate(self.work_rows):
            if f_date and w["date"] != f_date:
                continue
            if f_person != "All" and w["name"] != f_person:
                continue
            if f_role != "All" and w["role"] != f_role:
                continue
            if f_client and f_client not in w["client"].lower():
                continue
            if f_status != "All" and w["status"] != f_status:
                continue

            hrs = float(w.get("hours", 0) or 0)
            total_hours += hrs
            hrs_per_person_day[(w["date"], w["name"])] += hrs

            tag = ()
            if w["status"] == "Pending":
                tag = ("pending",)
            elif w["status"] == "Done":
                tag = ("done",)

            proof_flag = "Yes" if w.get("work_proof") else ""
            self.tree_work.insert(
                "",
                "end",
                iid=str(idx),
                values=(
                    w["sl_no"], w["date"], w["name"], w["role"], w["client"], w["category"],
                    w["task"], w["start_time"], w["end_time"], hrs, w["status"], proof_flag,
                ),
                tags=tag,
            )

        self.lbl_work_totals.config(text=f"Total Hours: {round(total_hours, 2)}")
        for (dt, nm), h in sorted(hrs_per_person_day.items(), reverse=True):
            self.tree_hrs.insert("", "end", values=(dt, nm, round(h, 2)))

    def _on_work_select(self, _event):
        sel = self.tree_work.selection()
        if not sel:
            return
        idx = int(sel[0])
        self.selected_work_index = idx
        w = self.work_rows[idx]
        self.var_w_date.set(w["date"])
        self.var_w_name.set(w["name"])
        self.var_w_role.set(w["role"])
        self.var_w_client.set(w["client"])
        self.var_w_cat.set(w["category"])
        self.var_w_task.set(w["task"])
        self.var_w_start.set(w["start_time"])
        self.var_w_end.set(w["end_time"])
        self.var_w_hrs.set(str(w["hours"]))
        self.var_w_status.set(w["status"])
        self.var_w_remarks.set(w["remarks"])
        self.var_w_proof.set(w.get("work_proof", ""))

    def _collect_work_form(self):
        name = self.var_w_name.get().strip()
        date_s = format_date_iso(self.var_w_date.get())
        task = self.var_w_task.get().strip()
        if not name or not parse_date_flexible(date_s) or not task:
            messagebox.showwarning(APP_TITLE, "Please fill in valid Date (YYYY-MM-DD), Name, and Task Description.")
            return None
        start_s = self.var_w_start.get().strip()
        end_s = self.var_w_end.get().strip()
        hrs = calculate_hours(start_s, end_s)
        return {
            "sl_no": 0,
            "date": date_s,
            "name": name,
            "role": self.var_w_role.get(),
            "client": self.var_w_client.get().strip(),
            "category": self.var_w_cat.get(),
            "task": task,
            "start_time": start_s,
            "end_time": end_s,
            "hours": hrs,
            "status": self.var_w_status.get(),
            "remarks": self.var_w_remarks.get().strip(),
            "work_proof": self.var_w_proof.get().strip(),
        }

    def _add_work_entry(self):
        entry = self._collect_work_form()
        if not entry:
            return
        entry["sl_no"] = len(self.work_rows) + 1
        self.work_rows.append(entry)
        if self._save_work_to_excel():
            self._update_person_dropdowns()
            self.refresh_work_views()
            self._clear_work_form()
            self._set_status(f"Added work entry for {entry['name']}.")

    def _update_work_entry(self):
        if self.selected_work_index is None or self.selected_work_index >= len(self.work_rows):
            messagebox.showinfo(APP_TITLE, "Select a work entry in the table first.")
            return
        entry = self._collect_work_form()
        if not entry:
            return
        entry["sl_no"] = self.selected_work_index + 1
        self.work_rows[self.selected_work_index] = entry
        if self._save_work_to_excel():
            self._update_person_dropdowns()
            self.refresh_work_views()
            self._set_status(f"Updated work entry for {entry['name']}.")

    def _delete_work_entry(self):
        if self.selected_work_index is None or self.selected_work_index >= len(self.work_rows):
            messagebox.showinfo(APP_TITLE, "Select a work entry to delete.")
            return
        if not messagebox.askyesno(APP_TITLE, "Delete the selected work entry?"):
            return
        self.work_rows.pop(self.selected_work_index)
        if self._save_work_to_excel():
            self._clear_work_form()
            self._update_person_dropdowns()
            self.refresh_work_views()
            self._set_status("Deleted work entry.")

    def _clear_work_form(self):
        self.selected_work_index = None
        self.var_w_name.set("")
        self.var_w_client.set("")
        self.var_w_task.set("")
        self.var_w_remarks.set("")
        self.var_w_proof.set("")
        self.var_w_status.set("Pending")

    # -----------------------------------------------------------------------
    # WORK PROOF (SCREENSHOT) & IDLE MONITOR TOGGLES
    # -----------------------------------------------------------------------
    def _capture_work_proof(self):
        if not self.var_work_proof_enabled.get():
            messagebox.showinfo(APP_TITLE, "Work Proof is currently switched OFF. Enable it in the bottom bar to capture screenshots.")
            return
        if mss is None or Image is None:
            messagebox.showerror(APP_TITLE, "mss or Pillow is missing. Cannot capture screenshot.")
            return
        try:
            base_dir = self.data_manager.filepath.parent if self.data_manager.filepath else APP_DIR
            proof_dir = base_dir / "work_proofs"
            proof_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            out_path = proof_dir / f"proof_{ts}.png"

            with mss.mss() as sct:
                monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
                shot = sct.grab(monitor)
                img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
                img.save(out_path, "PNG")

            self.var_w_proof.set(str(out_path))
            win_title = get_active_window_title()
            if win_title and not self.var_w_remarks.get().strip():
                self.var_w_remarks.set(f"Window: {win_title[:50]}")
            self._set_status(f"Captured Work Proof: {out_path.name}")
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Could not capture screenshot:\n{exc}")

    def _toggle_work_proof(self):
        enabled = self.var_work_proof_enabled.get()
        self.settings["work_proof_enabled"] = enabled
        save_settings(self.settings)
        self.btn_work_proof.config(state="normal" if enabled else "disabled")

    def _toggle_idle_monitor(self):
        enabled = self.var_idle_enabled.get()
        self.settings["idle_monitor_enabled"] = enabled
        save_settings(self.settings)
        if enabled:
            self.idle_monitor.start()
        else:
            self.idle_monitor.stop()
            self.lbl_idle.config(text="Idle Check: OFF")

    def _update_idle_label(self):
        if self.var_idle_enabled.get() and self.idle_monitor.running:
            secs = self.idle_monitor.get_idle_seconds()
            mins, rem = divmod(secs, 60)
            self.lbl_idle.config(text=f"Idle: {mins:02d}m {rem:02d}s")
        elif self.var_idle_enabled.get():
            self.lbl_idle.config(text="Idle: Unavailable")
        self.root.after(1000, self._update_idle_label)

    # -----------------------------------------------------------------------
    # EXPORT FILTERING & GENERATION
    # -----------------------------------------------------------------------
    def _get_filtered_export_data(self):
        from_d = parse_date_flexible(self.var_exp_from.get())
        to_d = parse_date_flexible(self.var_exp_to.get())
        if not from_d or not to_d:
            messagebox.showwarning(APP_TITLE, "Please enter valid From and To dates (YYYY-MM-DD).")
            return None
        if from_d > to_d:
            messagebox.showwarning(APP_TITLE, "From Date cannot be after To Date.")
            return None

        person = self.var_exp_person.get()
        role = self.var_exp_role.get()

        # Map person -> roles seen in work entries so role filter can also filter attendance if desired
        person_roles = defaultdict(set)
        for w in self.work_rows:
            if w["name"]:
                person_roles[w["name"]].add(w["role"])

        att_filtered = []
        for r in self.attendance_rows:
            d = parse_date_flexible(r["date"])
            if not d or not (from_d <= d <= to_d):
                continue
            if person != "All" and r["name"] != person:
                continue
            if role != "All" and role not in person_roles.get(r["name"], set()):
                continue
            att_filtered.append(r)

        work_filtered = []
        for w in self.work_rows:
            d = parse_date_flexible(w["date"])
            if not d or not (from_d <= d <= to_d):
                continue
            if person != "All" and w["name"] != person:
                continue
            if role != "All" and w["role"] != role:
                continue
            work_filtered.append(w)

        return (
            att_filtered,
            work_filtered,
            from_d.strftime("%Y-%m-%d"),
            to_d.strftime("%Y-%m-%d"),
            person,
            role,
        )

    def _export_pdf(self):
        data = self._get_filtered_export_data()
        if not data:
            return
        att_f, work_f, from_s, to_s, person, role = data

        pdf_path = filedialog.asksaveasfilename(
            title="Save Report as PDF",
            defaultextension=".pdf",
            initialfile=f"Nundi_Staff_Desk_Report_{from_s}_to_{to_s}.pdf",
            filetypes=[("PDF Files", "*.pdf")],
        )
        if not pdf_path:
            return
        try:
            json_path = export_report_pdf(
                pdf_path,
                att_f,
                work_f,
                from_s,
                to_s,
                person_filter=person,
                role_filter=role,
                group_by=self.var_exp_group.get(),
            )
            self._set_status(f"Saved PDF & {json_path.name}")
            open_file_with_default_app(pdf_path)
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Failed to export PDF:\n{exc}")

    def _export_excel(self):
        data = self._get_filtered_export_data()
        if not data:
            return
        att_f, work_f, from_s, to_s, person, role = data

        xlsx_path = filedialog.asksaveasfilename(
            title="Save Report as Excel",
            defaultextension=".xlsx",
            initialfile=f"Nundi_Staff_Desk_Report_{from_s}_to_{to_s}.xlsx",
            filetypes=[("Excel Files", "*.xlsx")],
        )
        if not xlsx_path:
            return
        try:
            export_report_excel(
                xlsx_path,
                att_f,
                work_f,
                from_s,
                to_s,
                person_filter=person,
                role_filter=role,
            )
            self._set_status(f"Saved Excel report: {Path(xlsx_path).name}")
            open_file_with_default_app(xlsx_path)
        except Exception as exc:
            messagebox.showerror(APP_TITLE, f"Failed to export Excel:\n{exc}")

    def _set_status(self, text):
        self.lbl_status.config(text=f"{APP_TITLE} | {FIRM_NAME} | {AUTHOR_NAME}  —  {text}")

    def _on_close(self):
        self.idle_monitor.stop()
        self.root.destroy()


# ---------------------------------------------------------------------------
# 10. ENTRY POINT
# ---------------------------------------------------------------------------
def main():
    root = tk.Tk()
    if MISSING_LIBS:
        messagebox.showerror(
            APP_TITLE,
            "The following required Python libraries are missing:\n\n"
            + ", ".join(MISSING_LIBS)
            + "\n\nPlease install them using:\npip install openpyxl Pillow mss pynput reportlab",
        )
        root.destroy()
        return

    app = NundiStaffDeskApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
