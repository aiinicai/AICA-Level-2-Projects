"""Reminder data-access layer for MailMate AI (Phase 6)."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from database.db import ensure_db, get_connection, now_iso
from database.models import (
    DEFAULT_RECURRENCE,
    Reminder,
    ValidationError,
    clean_reminder_message,
    parse_remind_at,
    validate_recurrence,
    validate_reminder_title,
)

DbPath = str | Path | None
_UNSET: Any = object()


class ReminderNotFoundError(LookupError):
    """Raised when a reminder ID does not exist."""


def _iso_dt(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat(sep=" ", timespec="seconds")


def _require_id(reminder_id: Any) -> int:
    if isinstance(reminder_id, bool) or not isinstance(reminder_id, int) or reminder_id < 1:
        raise ValidationError(f"Invalid reminder ID: {reminder_id!r}.")
    return reminder_id


def _next_occurrence(dt: datetime, recurrence: str) -> datetime | None:
    if recurrence == "daily":
        return dt + timedelta(days=1)
    if recurrence == "weekly":
        return dt + timedelta(weeks=1)
    if recurrence == "monthly":
        year = dt.year + (dt.month // 12)
        month = (dt.month % 12) + 1
        last_day = calendar.monthrange(year, month)[1]
        return dt.replace(year=year, month=month, day=min(dt.day, last_day))
    return None


def _sync_live_exports_if_default(db_path: DbPath) -> None:
    """Keep today's CSV/Word output sheet updated automatically for the live DB."""
    if db_path is not None:
        return
    try:
        from services.export_service import sync_daily_reminder_exports

        sync_daily_reminder_exports()
    except Exception:  # noqa: BLE001 - export sync must never break reminder persistence
        pass


def get_active_reminder_for_task(task_id: int, db_path: DbPath = None) -> Reminder | None:
    """Return the active Scheduled reminder linked to task_id, if any."""
    _require_id(task_id)
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM reminders WHERE task_id = ? AND status = 'Scheduled' ORDER BY id ASC LIMIT 1",
            (task_id,),
        ).fetchone()
    return Reminder.from_row(row) if row else None


def get_active_reminders_by_task(db_path: DbPath = None) -> dict[int, Reminder]:
    """Return a mapping of task_id -> active Scheduled reminder."""
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM reminders WHERE task_id IS NOT NULL AND status = 'Scheduled' ORDER BY id ASC"
        ).fetchall()
    return {int(r["task_id"]): Reminder.from_row(r) for r in rows}


def create_reminder(
    title: str,
    remind_at: datetime | str,
    message: str = "",
    task_id: int | None = None,
    recurrence: str = DEFAULT_RECURRENCE,
    db_path: DbPath = None,
) -> Reminder:
    """Validate and schedule a new reminder."""
    clean_title = validate_reminder_title(title)
    clean_dt = parse_remind_at(remind_at)
    clean_msg = clean_reminder_message(message)
    clean_rec = validate_recurrence(recurrence)
    if task_id is not None:
        _require_id(task_id)
        existing = get_active_reminder_for_task(task_id, db_path=db_path)
        if existing is not None:
            raise ValidationError(
                f"Task TSK-{task_id:04d} already has an active reminder ({existing.display_id}). "
                "Edit the existing reminder instead."
            )

    ts = now_iso()
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO reminders (task_id, title, message, remind_at, status, recurrence, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'Scheduled', ?, ?, ?)
            """,
            (task_id, clean_title, clean_msg, _iso_dt(clean_dt), clean_rec, ts, ts),
        )
        row = conn.execute("SELECT * FROM reminders WHERE id = ?", (cursor.lastrowid,)).fetchone()
    _sync_live_exports_if_default(db_path)
    return Reminder.from_row(row)


def get_reminder(reminder_id: int, db_path: DbPath = None) -> Reminder | None:
    _require_id(reminder_id)
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,)).fetchone()
    _sync_live_exports_if_default(db_path)
    return Reminder.from_row(row) if row else None


def edit_reminder(
    reminder_id: int,
    *,
    title: Any = _UNSET,
    remind_at: Any = _UNSET,
    message: Any = _UNSET,
    task_id: Any = _UNSET,
    recurrence: Any = _UNSET,
    db_path: DbPath = None,
) -> Reminder:
    """Update editable fields on an existing reminder."""
    _require_id(reminder_id)
    changes: dict[str, Any] = {}
    if title is not _UNSET:
        changes["title"] = validate_reminder_title(title)
    if remind_at is not _UNSET:
        changes["remind_at"] = _iso_dt(parse_remind_at(remind_at))
    if message is not _UNSET:
        changes["message"] = clean_reminder_message(message)
    if task_id is not _UNSET:
        if task_id is not None:
            _require_id(task_id)
        changes["task_id"] = task_id
    if recurrence is not _UNSET:
        changes["recurrence"] = validate_recurrence(recurrence)

    ensure_db(db_path)
    with get_connection(db_path) as conn:
        current = conn.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,)).fetchone()
        if current is None:
            raise ReminderNotFoundError(f"Reminder {reminder_id} was not found.")
        if changes:
            changes["updated_at"] = now_iso()
            assignments = ", ".join(f"{col} = ?" for col in changes)
            conn.execute(f"UPDATE reminders SET {assignments} WHERE id = ?", [*changes.values(), reminder_id])
        row = conn.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,)).fetchone()
    _sync_live_exports_if_default(db_path)
    return Reminder.from_row(row)


def cancel_reminder(reminder_id: int, db_path: DbPath = None) -> Reminder:
    _require_id(reminder_id)
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        current = conn.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,)).fetchone()
        if current is None:
            raise ReminderNotFoundError(f"Reminder {reminder_id} was not found.")
        conn.execute(
            "UPDATE reminders SET status = 'Cancelled', updated_at = ? WHERE id = ?",
            (now_iso(), reminder_id),
        )
        row = conn.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,)).fetchone()
    _sync_live_exports_if_default(db_path)
    return Reminder.from_row(row)


def complete_reminder(reminder_id: int, db_path: DbPath = None) -> Reminder:
    """Mark a reminder completed (Acknowledged) and schedule next occurrence if recurring."""
    _require_id(reminder_id)
    ensure_db(db_path)
    ts = now_iso()
    with get_connection(db_path) as conn:
        current = conn.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,)).fetchone()
        if current is None:
            raise ReminderNotFoundError(f"Reminder {reminder_id} was not found.")
        rem = Reminder.from_row(current)
        conn.execute(
            """
            UPDATE reminders
            SET status = 'Acknowledged',
                delivered_at = COALESCE(delivered_at, ?),
                updated_at = ?
            WHERE id = ?
            """,
            (ts, ts, reminder_id),
        )
        if rem.status == "Scheduled" and rem.recurrence != "none":
            nxt = _next_occurrence(rem.remind_at, rem.recurrence)
            if nxt is not None:
                conn.execute(
                    """
                    INSERT INTO reminders (task_id, title, message, remind_at, status, recurrence, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 'Scheduled', ?, ?, ?)
                    """,
                    (rem.task_id, rem.title, rem.message, _iso_dt(nxt), rem.recurrence, ts, ts),
                )
        row = conn.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,)).fetchone()
    _sync_live_exports_if_default(db_path)
    return Reminder.from_row(row)


def claim_due_reminders(now: datetime | None = None, db_path: DbPath = None) -> list[Reminder]:
    """Atomically claim all due Scheduled reminders and mark them Sent (prevents duplicates)."""
    cutoff = _iso_dt(now or datetime.now())
    ts = now_iso()
    ensure_db(db_path)
    claimed: list[Reminder] = []
    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute(
            """
            SELECT * FROM reminders
            WHERE status = 'Scheduled' AND remind_at <= ?
            ORDER BY remind_at ASC, id ASC
            """,
            (cutoff,),
        ).fetchall()
        for row in rows:
            rem = Reminder.from_row(row)
            cur = conn.execute(
                """
                UPDATE reminders
                SET status = 'Sent', delivered_at = ?, updated_at = ?
                WHERE id = ? AND status = 'Scheduled'
                """,
                (ts, ts, rem.id),
            )
            if cur.rowcount == 1:
                updated_row = conn.execute("SELECT * FROM reminders WHERE id = ?", (rem.id,)).fetchone()
                claimed.append(Reminder.from_row(updated_row))
                if rem.recurrence != "none":
                    nxt = _next_occurrence(rem.remind_at, rem.recurrence)
                    if nxt is not None:
                        conn.execute(
                            """
                            INSERT INTO reminders (task_id, title, message, remind_at, status, recurrence, created_at, updated_at)
                            VALUES (?, ?, ?, ?, 'Scheduled', ?, ?, ?)
                            """,
                            (rem.task_id, rem.title, rem.message, _iso_dt(nxt), rem.recurrence, ts, ts),
                        )
    if claimed:
        _sync_live_exports_if_default(db_path)
    return claimed


def get_pending_reminders(now: datetime | None = None, db_path: DbPath = None) -> list[Reminder]:
    cutoff = _iso_dt(now or datetime.now())
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM reminders WHERE status = 'Scheduled' AND remind_at > ? ORDER BY remind_at ASC, id ASC",
            (cutoff,),
        ).fetchall()
    return [Reminder.from_row(r) for r in rows]


def get_overdue_reminders(now: datetime | None = None, db_path: DbPath = None) -> list[Reminder]:
    cutoff = _iso_dt(now or datetime.now())
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM reminders WHERE status = 'Scheduled' AND remind_at <= ? ORDER BY remind_at ASC, id ASC",
            (cutoff,),
        ).fetchall()
    return [Reminder.from_row(r) for r in rows]


def get_reminders_due_today(today: date | None = None, db_path: DbPath = None) -> list[Reminder]:
    target = (today or date.today()).strftime("%Y-%m-%d")
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM reminders
            WHERE status = 'Scheduled' AND date(remind_at) = ?
            ORDER BY remind_at ASC, id ASC
            """,
            (target,),
        ).fetchall()
    return [Reminder.from_row(r) for r in rows]


def get_reminder_history(limit: int = 50, db_path: DbPath = None) -> list[Reminder]:
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM reminders
            WHERE status IN ('Sent', 'Acknowledged', 'Cancelled')
            ORDER BY COALESCE(delivered_at, updated_at) DESC, id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [Reminder.from_row(r) for r in rows]


def clear_reminder_history(db_path: DbPath = None) -> int:
    """Delete Sent, Acknowledged, and Cancelled reminders while keeping Scheduled ones."""
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "DELETE FROM reminders WHERE status IN ('Sent', 'Acknowledged', 'Cancelled')"
        )
    deleted = int(cursor.rowcount)
    if deleted > 0:
        _sync_live_exports_if_default(db_path)
    return deleted


def get_reminder_stats(now: datetime | None = None, db_path: DbPath = None) -> dict[str, int]:
    current = now or datetime.now()
    cutoff = _iso_dt(current)
    today_str = current.strftime("%Y-%m-%d")
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*)                                                                AS total,
                COALESCE(SUM(status = 'Scheduled'), 0)                                  AS scheduled,
                COALESCE(SUM(status = 'Scheduled' AND remind_at > ?), 0)                AS upcoming,
                COALESCE(SUM(status = 'Scheduled' AND remind_at <= ?), 0)               AS overdue,
                COALESCE(SUM(status = 'Scheduled' AND date(remind_at) = ?), 0)          AS due_today,
                COALESCE(SUM(status = 'Sent'), 0)                                       AS sent,
                COALESCE(SUM(status = 'Acknowledged'), 0)                               AS completed,
                COALESCE(SUM(status = 'Cancelled'), 0)                                  AS cancelled
            FROM reminders
            """,
            (cutoff, cutoff, today_str),
        ).fetchone()
    return {k: int(row[k]) for k in row.keys()}
