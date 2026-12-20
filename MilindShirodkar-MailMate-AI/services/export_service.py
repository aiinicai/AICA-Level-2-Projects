"""Daily auto-updating Excel (.xlsx), CSV, and Word (.docx) reminder summary exports."""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from email.utils import parseaddr
from pathlib import Path

import config
from database.db import ensure_db, get_connection
from database.models import Reminder, Task

EXPORTS_DIR = config.BASE_DIR / "exports"
_GMAIL_ID_BRACKET_RE = re.compile(r"\[([a-zA-Z0-9_-]{6,})\]\s*$")


def _extract_sender_parts(task: Task | None, email_senders: dict[str, str]) -> tuple[str, str]:
    raw_sender = ""
    if task is not None:
        for part in (task.notes or "").split("|"):
            cleaned = part.strip()
            if cleaned.lower().startswith("from:"):
                raw_sender = cleaned[5:].strip()
                break
        if not raw_sender and task.source_email_ref:
            m = _GMAIL_ID_BRACKET_RE.search(task.source_email_ref)
            if m:
                raw_sender = email_senders.get(m.group(1), "")
    if not raw_sender:
        return "", ""
    name, addr = parseaddr(raw_sender)
    return (name.strip() or addr.strip(), addr.strip())


def _load_export_context(db_path: str | Path | None = None) -> tuple[list[Reminder], dict[int, Task], dict[str, str]]:
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        rem_rows = conn.execute("SELECT * FROM reminders ORDER BY remind_at ASC, id ASC").fetchall()
        task_rows = conn.execute("SELECT * FROM tasks").fetchall()
        email_rows = conn.execute("SELECT gmail_message_id, sender FROM email_metadata").fetchall()

    reminders = [Reminder.from_row(r) for r in rem_rows]
    tasks_by_id = {t.id: t for t in (Task.from_row(r) for r in task_rows)}
    email_senders = {str(r["gmail_message_id"]): str(r["sender"] or "") for r in email_rows}
    return reminders, tasks_by_id, email_senders


def _include_in_daily_sheet(rem: Reminder, current: datetime) -> bool:
    """Include previous overdue items + reminders scheduled, created, or updated today."""
    today = current.date()
    if rem.status == "Scheduled" and rem.remind_at <= current:
        return True
    if rem.remind_at.date() == today:
        return True
    if rem.created_at.date() == today or rem.updated_at.date() == today:
        return True
    if rem.delivered_at is not None and rem.delivered_at.date() == today:
        return True
    return False


def _work_description(rem: Reminder, task: Task | None) -> str:
    """Return a single non-repetitive Description of Work."""
    if task is not None and task.description.strip():
        desc = task.description.strip()
        if rem.title.strip() and rem.title.strip().lower() != desc.lower():
            return f"{desc} ({rem.title.strip()})"
        return desc
    return rem.title.strip()


def _status_label(rem: Reminder) -> str:
    return "Completed" if rem.status == "Acknowledged" else rem.status


def _row_values(rem: Reminder, task: Task | None, email_senders: dict[str, str]) -> list[str]:
    s_name, s_email = _extract_sender_parts(task, email_senders)
    task_due = task.due_date.strftime("%Y-%m-%d") if (task and task.due_date) else ""
    return [
        rem.display_id,
        _work_description(rem, task),
        s_name,
        s_email,
        task.category if task else "",
        task.assigned_to if task else "",
        task_due,
        rem.remind_at.strftime("%Y-%m-%d %H:%M"),
        _status_label(rem),
        rem.recurrence,
        task.display_id if task else "",
        rem.delivered_at.strftime("%Y-%m-%d %H:%M") if rem.delivered_at else "",
    ]


_SHEET_HEADERS = [
    "ID",
    "Description of Work",
    "Sender Name",
    "Sender Email",
    "Category",
    "Assigned Staff",
    "Task Due Date",
    "Reminder Date & Time",
    "Status",
    "Repeat",
    "Linked Task",
    "Delivered / Completed At",
]


def build_reminders_xlsx_bytes(now: datetime | None = None, db_path: str | Path | None = None) -> bytes | None:
    """Render today's active/overdue/updated reminders as a multi-tab Excel (.xlsx) workbook."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
    except ImportError:
        return None

    current = now or datetime.now()
    today = current.date()
    reminders, tasks_by_id, email_senders = _load_export_context(db_path=db_path)
    reminders = [r for r in reminders if _include_in_daily_sheet(r, current)]

    overdue = [r for r in reminders if r.status == "Scheduled" and r.remind_at <= current]
    due_today = [r for r in reminders if r.status == "Scheduled" and r.remind_at.date() == today]
    upcoming = [r for r in reminders if r.status == "Scheduled" and r.remind_at > current]
    history = [r for r in reminders if r.status in ("Sent", "Acknowledged", "Cancelled")]

    wb = Workbook()
    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum.append(["MailMate AI – Daily Reminders Summary", current.strftime("%d %b %Y, %I:%M %p")])
    ws_sum["A1"].font = Font(bold=True, size=13)
    ws_sum.append([])
    ws_sum.append(["Section", "Count"])
    ws_sum["A3"].font = Font(bold=True)
    ws_sum["B3"].font = Font(bold=True)
    ws_sum.append(["Overdue", len(overdue)])
    ws_sum.append(["Due Today", len(due_today)])
    ws_sum.append(["Upcoming Pending", len(upcoming)])
    ws_sum.append(["History (Sent / Completed / Cancelled)", len(history)])
    ws_sum.column_dimensions["A"].width = 38
    ws_sum.column_dimensions["B"].width = 24

    for tab_name, items in (
        ("Overdue", overdue),
        ("Due Today", due_today),
        ("Upcoming Pending", upcoming),
        ("History", history),
    ):
        ws = wb.create_sheet(title=tab_name)
        ws.append(_SHEET_HEADERS)
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for rem in items:
            task = tasks_by_id.get(rem.task_id) if rem.task_id else None
            ws.append(_row_values(rem, task, email_senders))
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 48)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def build_reminders_csv_bytes(now: datetime | None = None, db_path: str | Path | None = None) -> bytes:
    """Render today's active/overdue/updated reminders without duplicate columns as CSV bytes."""
    current = now or datetime.now()
    reminders, tasks_by_id, email_senders = _load_export_context(db_path=db_path)
    reminders = [r for r in reminders if _include_in_daily_sheet(r, current)]

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Section", *_SHEET_HEADERS])
    for r in reminders:
        t = tasks_by_id.get(r.task_id) if r.task_id else None
        if r.status == "Scheduled":
            section = "Overdue" if r.remind_at <= current else "Upcoming Pending"
        else:
            section = "History"
        writer.writerow([section, *_row_values(r, t, email_senders)])
    return buf.getvalue().encode("utf-8-sig")


def build_reminders_docx_bytes(now: datetime | None = None, db_path: str | Path | None = None) -> bytes | None:
    """Render the daily reminder summary as a Word (.docx) file in memory."""
    try:
        from docx import Document
    except ImportError:
        return None

    current = now or datetime.now()
    reminders, tasks_by_id, email_senders = _load_export_context(db_path=db_path)
    reminders = [r for r in reminders if _include_in_daily_sheet(r, current)]

    overdue = [r for r in reminders if r.status == "Scheduled" and r.remind_at <= current]
    pending = [r for r in reminders if r.status == "Scheduled" and r.remind_at > current]
    completed = [r for r in reminders if r.status in ("Sent", "Acknowledged")]
    cancelled = [r for r in reminders if r.status == "Cancelled"]

    doc = Document()
    doc.add_heading(f"MailMate AI – Daily Reminders Sheet ({current.strftime('%d %b %Y')})", level=0)
    doc.add_paragraph(
        f"Last Updated: {current.strftime('%d %b %Y, %I:%M %p')}\n"
        f"Overdue: {len(overdue)} | Upcoming Pending: {len(pending)} | "
        f"Sent / Completed: {len(completed)} | Cancelled: {len(cancelled)}"
    )

    for section_title, items in (
        ("Overdue Reminders", overdue),
        ("Upcoming Pending Reminders", pending),
        ("Sent / Completed Reminders", completed),
        ("Cancelled Reminders", cancelled),
    ):
        doc.add_heading(f"{section_title} ({len(items)})", level=1)
        if not items:
            doc.add_paragraph("None.")
            continue
        table = doc.add_table(rows=1, cols=8)
        table.style = "Light Shading Accent 1"
        headers = (
            "ID", "Description of Work", "Sender Name", "Sender Email",
            "Category", "Assigned Staff", "Due / Reminder Time", "Status",
        )
        for idx, hdr in enumerate(headers):
            table.rows[0].cells[idx].text = hdr
        for r in items:
            t = tasks_by_id.get(r.task_id) if r.task_id else None
            s_name, s_email = _extract_sender_parts(t, email_senders)
            work_desc = _work_description(r, t)
            due_str = r.remind_at.strftime("%d %b %Y, %I:%M %p")
            if t and t.due_date:
                due_str = f"Task: {t.due_date.strftime('%d %b %Y')}\nRem: {due_str}"
            row = table.add_row().cells
            row[0].text = r.display_id
            row[1].text = work_desc
            row[2].text = s_name or "—"
            row[3].text = s_email or "—"
            row[4].text = t.category if t else "—"
            row[5].text = (t.assigned_to or "Unassigned") if t else "—"
            row[6].text = due_str
            row[7].text = _status_label(r)

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def sync_daily_reminder_exports(
    now: datetime | None = None,
    db_path: str | Path | None = None,
    exports_dir: Path | None = None,
) -> tuple[Path, Path | None]:
    """Create or overwrite today's CSV and Word (.docx) reminder files."""
    current = now or datetime.now()
    out_dir = exports_dir or EXPORTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = current.strftime("%Y-%m-%d")

    sheet_path = out_dir / f"MailMate_Reminders_{stamp}.csv"
    sheet_path.write_bytes(build_reminders_csv_bytes(now=current, db_path=db_path))

    docx_path: Path | None = None
    docx_bytes = build_reminders_docx_bytes(now=current, db_path=db_path)
    if docx_bytes is not None:
        docx_path = out_dir / f"MailMate_Reminders_{stamp}.docx"
        docx_path.write_bytes(docx_bytes)
    return sheet_path, docx_path


# ---------------------------------------------------------------------------
# Task Board Exports (as on date)
# ---------------------------------------------------------------------------
_TASK_HEADERS = [
    "ID",
    "Description of Work",
    "Category",
    "Assigned Staff",
    "Priority",
    "Status",
    "Due Date",
    "Sender Name",
    "Sender Email",
    "Created At",
    "Completed At",
    "Notes",
]


def _task_row_values(t: Task, email_senders: dict[str, str], current: datetime) -> list[str]:
    s_name, s_email = _extract_sender_parts(t, email_senders)
    effective_due = t.due_date or current.date()
    return [
        t.display_id,
        t.description,
        t.category,
        t.assigned_to or "Unassigned",
        t.priority,
        t.status,
        effective_due.strftime("%Y-%m-%d"),
        s_name,
        s_email,
        t.created_at.strftime("%Y-%m-%d %H:%M"),
        t.completed_at.strftime("%Y-%m-%d %H:%M") if t.completed_at else "",
        t.notes or "",
    ]


def _split_task_buckets(now: datetime, db_path: str | Path | None) -> tuple[dict[str, list[Task]], dict[str, str]]:
    from datetime import timedelta
    from database import task_repository as task_repo

    today = now.date()
    _, _, email_senders = _load_export_context(db_path=db_path)
    all_tasks = task_repo.list_tasks(db_path=db_path)
    overdue = [t for t in all_tasks if not t.is_completed and t.due_date and t.due_date < today]
    due_today = [t for t in all_tasks if not t.is_completed and t.due_date == today]
    due_soon = [
        t for t in all_tasks
        if not t.is_completed and t.due_date and today < t.due_date <= today + timedelta(days=7)
    ]
    open_tasks = [t for t in all_tasks if not t.is_completed]
    completed = [t for t in all_tasks if t.is_completed]
    return (
        {
            "Overdue": overdue,
            "Due Today": due_today,
            "Next 7 Days": due_soon,
            "All Open Tasks": open_tasks,
            "Completed": completed,
        },
        email_senders,
    )


def build_task_board_xlsx_bytes(now: datetime | None = None, db_path: str | Path | None = None) -> bytes | None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
    except ImportError:
        return None

    current = now or datetime.now()
    buckets, email_senders = _split_task_buckets(current, db_path)

    wb = Workbook()
    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum.append(["MailMate AI – Task Board as on", current.strftime("%d %b %Y, %I:%M %p")])
    ws_sum["A1"].font = Font(bold=True, size=13)
    ws_sum.append([])
    ws_sum.append(["Board Section", "Task Count"])
    ws_sum["A3"].font = Font(bold=True)
    ws_sum["B3"].font = Font(bold=True)
    for name, items in buckets.items():
        ws_sum.append([name, len(items)])
    ws_sum.column_dimensions["A"].width = 28
    ws_sum.column_dimensions["B"].width = 24

    for tab_name, items in buckets.items():
        ws = wb.create_sheet(title=tab_name)
        ws.append(_TASK_HEADERS)
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for task in items:
            ws.append(_task_row_values(task, email_senders, current))
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 45)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def build_task_board_csv_bytes(now: datetime | None = None, db_path: str | Path | None = None) -> bytes:
    from database import task_repository as task_repo

    current = now or datetime.now()
    today = current.date()
    _, _, email_senders = _load_export_context(db_path=db_path)
    all_tasks = task_repo.list_tasks(db_path=db_path)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["As On Date", "Board Bucket", *_TASK_HEADERS])
    for t in all_tasks:
        if t.is_completed:
            bucket = "Completed"
        elif t.due_date and t.due_date < today:
            bucket = "Overdue"
        elif t.due_date == today:
            bucket = "Due Today"
        else:
            bucket = "Open"
        writer.writerow([current.strftime("%Y-%m-%d"), bucket, *_task_row_values(t, email_senders, current)])
    return buf.getvalue().encode("utf-8-sig")


def build_task_board_docx_bytes(now: datetime | None = None, db_path: str | Path | None = None) -> bytes | None:
    try:
        from docx import Document
    except ImportError:
        return None

    current = now or datetime.now()
    buckets, email_senders = _split_task_buckets(current, db_path)

    doc = Document()
    doc.add_heading(f"MailMate AI – Task Board (As on {current.strftime('%d %b %Y')})", level=0)
    doc.add_paragraph(
        f"Generated: {current.strftime('%d %b %Y, %I:%M %p')}\n"
        + " | ".join(f"{name}: {len(items)}" for name, items in buckets.items())
    )
    for name, items in buckets.items():
        doc.add_heading(f"{name} ({len(items)})", level=1)
        if not items:
            doc.add_paragraph("None.")
            continue
        table = doc.add_table(rows=1, cols=7)
        table.style = "Light Shading Accent 1"
        for idx, hdr in enumerate(("ID", "Description of Work", "Category", "Assigned Staff", "Priority", "Due Date", "Status")):
            table.rows[0].cells[idx].text = hdr
        for t in items:
            row = table.add_row().cells
            row[0].text = t.display_id
            row[1].text = t.description
            row[2].text = t.category
            row[3].text = t.assigned_to or "Unassigned"
            row[4].text = t.priority
            row[5].text = (t.due_date or current.date()).strftime("%d %b %Y")
            row[6].text = t.status

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
