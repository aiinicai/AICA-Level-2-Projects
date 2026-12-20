"""Domain models, constants and validation rules for MailMate AI.

The dataclasses mirror the SQLite tables defined in ``database/db.py``.
Validation here is the first line of defence; the database CHECK
constraints are the second.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

# ---------------------------------------------------------------------------
# Allowed values (kept in sync with the CHECK constraints in db.py)
# ---------------------------------------------------------------------------
PRIORITIES: tuple[str, ...] = ("High", "Medium", "Low")
STATUSES: tuple[str, ...] = ("Pending", "In Progress", "Completed")
OPEN_STATUSES: tuple[str, ...] = ("Pending", "In Progress")
TASK_CATEGORIES: tuple[str, ...] = (
    "Income Tax",
    "TDS",
    "GST",
    "MCA",
    "FEMA",
    "Accounting",
    "Audit",
    "General",
)
COMPLETED_STATUS = "Completed"
DEFAULT_PRIORITY = "Medium"
DEFAULT_STATUS = "Pending"
DEFAULT_CATEGORY = "General"

REMINDER_STATUSES: tuple[str, ...] = ("Scheduled", "Sent", "Acknowledged", "Cancelled")
RECURRENCE_OPTIONS: tuple[str, ...] = ("none", "daily", "weekly", "monthly")
DEFAULT_RECURRENCE = "none"
MAX_REMINDER_TITLE_LENGTH = 200
MAX_REMINDER_MESSAGE_LENGTH = 1000
ANALYSIS_TYPES: tuple[str, ...] = ("classification", "summary", "reply_draft", "task_extraction")

MAX_DESCRIPTION_LENGTH = 500
MAX_NOTES_LENGTH = 5000
MAX_SOURCE_REF_LENGTH = 300

DATE_FORMAT = "%Y-%m-%d"
DISPLAY_DATE_FORMAT = "%d %b %Y"


class ValidationError(ValueError):
    """Raised when user-supplied data fails validation."""


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------
def _parse_datetime(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    return datetime.fromisoformat(str(value))


def _parse_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    return datetime.strptime(str(value), DATE_FORMAT).date()


def format_display_date(value: date | datetime | None) -> str:
    """Return a human-friendly date such as '15 Dec 2026'."""
    if value is None:
        return "—"
    return value.strftime(DISPLAY_DATE_FORMAT)


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------
def validate_description(value: Any) -> str:
    """Return a trimmed, non-empty description or raise ValidationError."""
    if value is None or not isinstance(value, str):
        raise ValidationError("Task description is required.")
    cleaned = value.strip()
    if not cleaned:
        raise ValidationError("Task description is required and cannot be blank.")
    if len(cleaned) > MAX_DESCRIPTION_LENGTH:
        raise ValidationError(
            f"Task description is too long ({len(cleaned)} characters). "
            f"Maximum is {MAX_DESCRIPTION_LENGTH}."
        )
    return cleaned


def parse_due_date(value: Any) -> date | None:
    """Convert a date, datetime or 'YYYY-MM-DD' string into a date.

    Empty values mean "no due date". Anything else that cannot be parsed
    strictly raises ValidationError (e.g. '2026-02-30', '15/12/2026', 'soon').
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return datetime.strptime(text, DATE_FORMAT).date()
        except ValueError as exc:
            raise ValidationError(
                f"Invalid due date '{text}'. Use a real calendar date in YYYY-MM-DD format."
            ) from exc
    raise ValidationError(f"Invalid due date type: {type(value).__name__}.")


def validate_priority(value: Any) -> str:
    if value not in PRIORITIES:
        raise ValidationError(f"Invalid priority '{value}'. Choose one of: {', '.join(PRIORITIES)}.")
    return value


def validate_status(value: Any) -> str:
    if value not in STATUSES:
        raise ValidationError(f"Invalid status '{value}'. Choose one of: {', '.join(STATUSES)}.")
    return value


def validate_category(value: Any) -> str:
    if value is None or str(value).strip() == "":
        return DEFAULT_CATEGORY
    text = str(value).strip()
    lookup = {c.lower(): c for c in TASK_CATEGORIES}
    if text.lower() in lookup:
        return lookup[text.lower()]
    raise ValidationError(f"Invalid category '{value}'. Choose one of: {', '.join(TASK_CATEGORIES)}.")


def clean_notes(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError("Notes must be text.")
    cleaned = value.strip()
    if len(cleaned) > MAX_NOTES_LENGTH:
        raise ValidationError(f"Notes are too long. Maximum is {MAX_NOTES_LENGTH} characters.")
    return cleaned


def clean_source_ref(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError("Source email reference must be text.")
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > MAX_SOURCE_REF_LENGTH:
        raise ValidationError(
            f"Source email reference is too long. Maximum is {MAX_SOURCE_REF_LENGTH} characters."
        )
    return cleaned


def validate_reminder_title(value: Any) -> str:
    if value is None or not isinstance(value, str) or not value.strip():
        raise ValidationError("Reminder title is required.")
    cleaned = value.strip()
    if len(cleaned) > MAX_REMINDER_TITLE_LENGTH:
        raise ValidationError(f"Reminder title is too long (max {MAX_REMINDER_TITLE_LENGTH} chars).")
    return cleaned


def clean_reminder_message(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError("Reminder message must be text.")
    cleaned = value.strip()
    if len(cleaned) > MAX_REMINDER_MESSAGE_LENGTH:
        raise ValidationError(f"Reminder message is too long (max {MAX_REMINDER_MESSAGE_LENGTH} chars).")
    return cleaned


def validate_recurrence(value: Any) -> str:
    val = (str(value).strip().lower() if value is not None else DEFAULT_RECURRENCE) or DEFAULT_RECURRENCE
    if val not in RECURRENCE_OPTIONS:
        raise ValidationError(f"Invalid recurrence '{value}'. Choose one of: {', '.join(RECURRENCE_OPTIONS)}.")
    return val


def parse_remind_at(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value.replace(microsecond=0)
    if isinstance(value, str) and value.strip():
        try:
            return datetime.fromisoformat(value.strip()).replace(microsecond=0)
        except ValueError as exc:
            raise ValidationError(f"Invalid reminder date/time '{value}'. Use YYYY-MM-DD HH:MM:SS.") from exc
    raise ValidationError("Reminder date and time are required.")


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Task:
    id: int
    description: str
    source_email_id: int | None
    source_email_ref: str | None
    created_at: datetime
    updated_at: datetime
    due_date: date | None
    priority: str
    status: str
    notes: str
    completed_at: datetime | None
    category: str = DEFAULT_CATEGORY
    assigned_to: str = ""

    @property
    def display_id(self) -> str:
        return f"TSK-{self.id:04d}"

    @property
    def is_completed(self) -> bool:
        return self.status == COMPLETED_STATUS

    def days_until_due(self, today: date | None = None) -> int | None:
        if self.due_date is None:
            return None
        return (self.due_date - (today or date.today())).days

    def is_overdue(self, today: date | None = None) -> bool:
        days = self.days_until_due(today)
        return days is not None and days < 0 and not self.is_completed

    def due_label(self, today: date | None = None) -> str:
        """Short human-readable description of the due date."""
        if self.due_date is None:
            return "No due date"
        when = format_display_date(self.due_date)
        if self.is_completed:
            return f"Due {when}"
        days = self.days_until_due(today)
        if days < 0:
            plural = "day" if days == -1 else "days"
            return f"🚨 Overdue by {-days} {plural} ({when})"
        if days == 0:
            return f"📌 Due today ({when})"
        if days == 1:
            return f"Due tomorrow ({when})"
        return f"Due in {days} days ({when})"

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Task":
        return cls(
            id=row["id"],
            description=row["description"],
            source_email_id=row["source_email_id"],
            source_email_ref=row["source_email_ref"],
            created_at=_parse_datetime(row["created_at"]),
            updated_at=_parse_datetime(row["updated_at"]),
            due_date=_parse_date(row["due_date"]),
            priority=row["priority"],
            status=row["status"],
            notes=row["notes"] or "",
            completed_at=_parse_datetime(row["completed_at"]),
            category=(row["category"] if "category" in row.keys() and row["category"] else DEFAULT_CATEGORY),
            assigned_to=(row["assigned_to"] if "assigned_to" in row.keys() and row["assigned_to"] else ""),
        )


@dataclass(frozen=True)
class Reminder:
    """Reminder linked (optionally) to a task. Used from Phase 6."""

    id: int
    task_id: int | None
    title: str
    message: str
    remind_at: datetime
    status: str
    delivered_at: datetime | None
    created_at: datetime
    updated_at: datetime
    recurrence: str = DEFAULT_RECURRENCE

    @property
    def display_id(self) -> str:
        return f"REM-{self.id:04d}"

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Reminder":
        return cls(
            id=row["id"],
            task_id=row["task_id"],
            title=row["title"],
            message=row["message"] or "",
            remind_at=_parse_datetime(row["remind_at"]),
            status=row["status"],
            delivered_at=_parse_datetime(row["delivered_at"]),
            created_at=_parse_datetime(row["created_at"]),
            updated_at=_parse_datetime(row["updated_at"]),
            recurrence=(row["recurrence"] if "recurrence" in row.keys() and row["recurrence"] else DEFAULT_RECURRENCE),
        )


@dataclass(frozen=True)
class EmailMetadata:
    """Locally cached Gmail message metadata. Used from Phase 4."""

    id: int
    gmail_message_id: str
    gmail_thread_id: str | None
    sender: str | None
    recipients: str | None
    subject: str | None
    snippet: str | None
    received_at: datetime | None
    labels: str | None
    is_read: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "EmailMetadata":
        return cls(
            id=row["id"],
            gmail_message_id=row["gmail_message_id"],
            gmail_thread_id=row["gmail_thread_id"],
            sender=row["sender"],
            recipients=row["recipients"],
            subject=row["subject"],
            snippet=row["snippet"],
            received_at=_parse_datetime(row["received_at"]),
            labels=row["labels"],
            is_read=bool(row["is_read"]),
            created_at=_parse_datetime(row["created_at"]),
            updated_at=_parse_datetime(row["updated_at"]),
        )


@dataclass(frozen=True)
class AIAnalysis:
    """Stored AI output for an email. Used from Phase 3/5."""

    id: int
    email_id: int
    analysis_type: str
    model_name: str | None
    result_json: str
    confidence: float | None
    created_at: datetime

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "AIAnalysis":
        return cls(
            id=row["id"],
            email_id=row["email_id"],
            analysis_type=row["analysis_type"],
            model_name=row["model_name"],
            result_json=row["result_json"],
            confidence=row["confidence"],
            created_at=_parse_datetime(row["created_at"]),
        )


@dataclass(frozen=True)
class AppSetting:
    key: str
    value: str | None
    updated_at: datetime

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "AppSetting":
        return cls(key=row["key"], value=row["value"], updated_at=_parse_datetime(row["updated_at"]))
