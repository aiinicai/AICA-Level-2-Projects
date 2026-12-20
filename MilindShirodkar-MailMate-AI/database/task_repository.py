"""Task data-access layer for MailMate AI.

Every public function validates its input, talks to SQLite through
``database.db.get_connection`` and returns ``Task`` objects.
All functions accept an optional ``db_path`` so tests can use a temporary
database without touching the real one.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterable

from database.db import ensure_db, get_connection, now_iso
from database.models import (
    COMPLETED_STATUS,
    DATE_FORMAT,
    DEFAULT_CATEGORY,
    DEFAULT_PRIORITY,
    DEFAULT_STATUS,
    OPEN_STATUSES,
    PRIORITIES,
    STATUSES,
    TASK_CATEGORIES,
    Task,
    ValidationError,
    clean_notes,
    clean_source_ref,
    parse_due_date,
    validate_category,
    validate_description,
    validate_priority,
    validate_status,
)

DbPath = str | Path | None

_UNSET: Any = object()

_ORDER_BY = """
    ORDER BY CASE status WHEN 'Completed' THEN 1 ELSE 0 END,
             due_date IS NULL,
             due_date,
             CASE priority WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END,
             id
"""

_TASK_ID_PATTERN = re.compile(r"^(?:tsk-?)?0*(\d+)$", re.IGNORECASE)


class TaskNotFoundError(LookupError):
    """Raised when a task ID does not exist."""


def _iso(value: date | None) -> str | None:
    return value.strftime(DATE_FORMAT) if value else None


def _require_task_id(task_id: Any) -> int:
    if isinstance(task_id, bool) or not isinstance(task_id, int) or task_id < 1:
        raise ValidationError(f"Invalid task ID: {task_id!r}.")
    return task_id


# ---------------------------------------------------------------------------
# Create / read
# ---------------------------------------------------------------------------
def create_task(
    description: str,
    due_date: date | str | None = None,
    priority: str = DEFAULT_PRIORITY,
    status: str = DEFAULT_STATUS,
    notes: str | None = "",
    source_email_ref: str | None = None,
    source_email_id: int | None = None,
    category: str = DEFAULT_CATEGORY,
    assigned_to: str = "",
    db_path: DbPath = None,
) -> Task:
    """Validate and insert a new task, returning the stored Task."""
    clean_description = validate_description(description)
    clean_due = parse_due_date(due_date)
    clean_priority = validate_priority(priority)
    clean_status = validate_status(status)
    clean_category = validate_category(category)
    clean_assigned = (assigned_to or "").strip()[:120]
    clean_note_text = clean_notes(notes)
    clean_ref = clean_source_ref(source_email_ref)
    timestamp = now_iso()
    completed_at = timestamp if clean_status == COMPLETED_STATUS else None

    ensure_db(db_path)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO tasks (description, source_email_id, source_email_ref, created_at, updated_at,
                               due_date, priority, status, category, assigned_to, notes, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean_description,
                source_email_id,
                clean_ref,
                timestamp,
                timestamp,
                _iso(clean_due),
                clean_priority,
                clean_status,
                clean_category,
                clean_assigned,
                clean_note_text,
                completed_at,
            ),
        )
        new_id = cursor.lastrowid
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (new_id,)).fetchone()
    return Task.from_row(row)


def get_task(task_id: int, db_path: DbPath = None) -> Task | None:
    _require_task_id(task_id)
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return Task.from_row(row) if row else None


def list_tasks(
    statuses: Iterable[str] | None = None,
    priorities: Iterable[str] | None = None,
    categories: Iterable[str] | None = None,
    search: str | None = None,
    db_path: DbPath = None,
) -> list[Task]:
    """Return tasks filtered by status, priority, category and free-text search.

    Empty/None filters mean "no restriction". Search matches description,
    notes, source email reference, category, or a task ID such as '7' or 'TSK-0007'.
    Results: open tasks first, then by due date (no date last), then priority.
    """
    clauses: list[str] = []
    params: list[Any] = []

    status_list = [validate_status(s) for s in (statuses or [])]
    if status_list:
        clauses.append(f"status IN ({', '.join('?' * len(status_list))})")
        params.extend(status_list)

    priority_list = [validate_priority(p) for p in (priorities or [])]
    if priority_list:
        clauses.append(f"priority IN ({', '.join('?' * len(priority_list))})")
        params.extend(priority_list)

    category_list = [validate_category(c) for c in (categories or [])]
    if category_list:
        clauses.append(f"category IN ({', '.join('?' * len(category_list))})")
        params.extend(category_list)

    query = (search or "").strip()
    if query:
        escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        search_sql = (
            "description LIKE ? ESCAPE '\\' OR notes LIKE ? ESCAPE '\\' "
            "OR COALESCE(source_email_ref, '') LIKE ? ESCAPE '\\' "
            "OR COALESCE(assigned_to, '') LIKE ? ESCAPE '\\'"
        )
        search_params: list[Any] = [pattern, pattern, pattern, pattern]
        id_match = _TASK_ID_PATTERN.match(query)
        if id_match:
            search_sql += " OR id = ?"
            search_params.append(int(id_match.group(1)))
        clauses.append(f"({search_sql})")
        params.extend(search_params)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(f"SELECT * FROM tasks {where} {_ORDER_BY}", params).fetchall()
    return [Task.from_row(row) for row in rows]


# ---------------------------------------------------------------------------
# Update / delete
# ---------------------------------------------------------------------------
def update_task(
    task_id: int,
    *,
    description: Any = _UNSET,
    due_date: Any = _UNSET,
    priority: Any = _UNSET,
    status: Any = _UNSET,
    category: Any = _UNSET,
    assigned_to: Any = _UNSET,
    notes: Any = _UNSET,
    source_email_ref: Any = _UNSET,
    db_path: DbPath = None,
) -> Task:
    """Update only the supplied fields. Pass due_date=None to clear the due date."""
    _require_task_id(task_id)
    changes: dict[str, Any] = {}
    if description is not _UNSET:
        changes["description"] = validate_description(description)
    if due_date is not _UNSET:
        changes["due_date"] = _iso(parse_due_date(due_date))
    if priority is not _UNSET:
        changes["priority"] = validate_priority(priority)
    if status is not _UNSET:
        changes["status"] = validate_status(status)
    if category is not _UNSET:
        changes["category"] = validate_category(category)
    if assigned_to is not _UNSET:
        changes["assigned_to"] = (str(assigned_to or "")).strip()[:120]
    if notes is not _UNSET:
        changes["notes"] = clean_notes(notes)
    if source_email_ref is not _UNSET:
        changes["source_email_ref"] = clean_source_ref(source_email_ref)

    ensure_db(db_path)
    with get_connection(db_path) as conn:
        current = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if current is None:
            raise TaskNotFoundError(f"Task {task_id} was not found. It may have been deleted.")

        if "status" in changes:
            was_completed = current["status"] == COMPLETED_STATUS
            now_completed = changes["status"] == COMPLETED_STATUS
            if now_completed and not was_completed:
                changes["completed_at"] = now_iso()
            elif not now_completed:
                changes["completed_at"] = None

        if changes:
            changes["updated_at"] = now_iso()
            assignments = ", ".join(f"{column} = ?" for column in changes)
            conn.execute(
                f"UPDATE tasks SET {assignments} WHERE id = ?",
                [*changes.values(), task_id],
            )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return Task.from_row(row)


def complete_task(task_id: int, db_path: DbPath = None) -> Task:
    return update_task(task_id, status=COMPLETED_STATUS, db_path=db_path)


def reopen_task(task_id: int, db_path: DbPath = None) -> Task:
    return update_task(task_id, status=DEFAULT_STATUS, db_path=db_path)


def set_priority(task_id: int, priority: str, db_path: DbPath = None) -> Task:
    return update_task(task_id, priority=priority, db_path=db_path)


def set_due_date(task_id: int, due_date: date | str | None, db_path: DbPath = None) -> Task:
    return update_task(task_id, due_date=due_date, db_path=db_path)


def set_notes(task_id: int, notes: str | None, db_path: DbPath = None) -> Task:
    return update_task(task_id, notes=notes, db_path=db_path)


def delete_task(task_id: int, db_path: DbPath = None) -> bool:
    """Permanently delete a task (and any linked reminders). Returns True if deleted."""
    _require_task_id(task_id)
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Due-date views and statistics
# ---------------------------------------------------------------------------
def _open_tasks_where(extra_sql: str, params: list[Any], db_path: DbPath) -> list[Task]:
    placeholders = ", ".join("?" * len(OPEN_STATUSES))
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM tasks WHERE status IN ({placeholders}) AND {extra_sql} {_ORDER_BY}",
            [*OPEN_STATUSES, *params],
        ).fetchall()
    return [Task.from_row(row) for row in rows]


def get_overdue_tasks(today: date | None = None, db_path: DbPath = None) -> list[Task]:
    """Open tasks whose due date is before today."""
    today = today or date.today()
    return _open_tasks_where("due_date < ?", [_iso(today)], db_path)


def get_tasks_due_today(today: date | None = None, db_path: DbPath = None) -> list[Task]:
    """Open tasks due today."""
    today = today or date.today()
    return _open_tasks_where("due_date = ?", [_iso(today)], db_path)


def get_tasks_due_soon(days: int = 7, today: date | None = None, db_path: DbPath = None) -> list[Task]:
    """Open tasks due from tomorrow up to and including ``days`` days ahead."""
    today = today or date.today()
    return _open_tasks_where(
        "due_date > ? AND due_date <= ?",
        [_iso(today), _iso(today + timedelta(days=days))],
        db_path,
    )


def get_task_stats(today: date | None = None, db_path: DbPath = None) -> dict[str, int]:
    """Live counts used by the dashboard and the tasks page."""
    today = today or date.today()
    today_iso = _iso(today)
    week_iso = _iso(today + timedelta(days=7))
    ensure_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*)                                                     AS total,
                COALESCE(SUM(status != 'Completed'), 0)                      AS open,
                COALESCE(SUM(status = 'Pending'), 0)                         AS pending,
                COALESCE(SUM(status = 'In Progress'), 0)                     AS in_progress,
                COALESCE(SUM(status = 'Completed'), 0)                       AS completed,
                COALESCE(SUM(status != 'Completed' AND due_date < ?), 0)     AS overdue,
                COALESCE(SUM(status != 'Completed' AND due_date = ?), 0)     AS due_today,
                COALESCE(SUM(status != 'Completed' AND due_date > ? AND due_date <= ?), 0) AS due_soon,
                COALESCE(SUM(status != 'Completed' AND priority = 'High'), 0) AS high_priority_open
            FROM tasks
            """,
            (today_iso, today_iso, today_iso, week_iso),
        ).fetchone()
    return {key: int(row[key]) for key in row.keys()}


_REF_HASH_RE = re.compile(r"RefHash:\s*([a-f0-9]{8,})", re.IGNORECASE)
_WORD_RE = re.compile(r"[a-z0-9]{3,}")


def _task_tokens(text: str) -> set[str]:
    return set(_WORD_RE.findall((text or "").lower()))


def find_possible_duplicate_groups(
    *,
    include_completed: bool = False,
    db_path: DbPath = None,
) -> list[dict[str, Any]]:
    """Group tasks that look like duplicates (same source email, hash, or similar text)."""
    statuses = list(STATUSES) if include_completed else list(OPEN_STATUSES)
    tasks = list_tasks(statuses=statuses, db_path=db_path)
    n = len(tasks)
    if n < 2:
        return []

    parent = list(range(n))
    reasons: dict[tuple[int, int], str] = {}

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int, reason: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
        reasons[(min(a, b), max(a, b))] = reason

    for i in range(n):
        ti = tasks[i]
        desc_i = " ".join(ti.description.lower().split())
        tok_i = _task_tokens(ti.description)
        ref_i = (ti.source_email_ref or "").strip().lower()
        hash_i = _REF_HASH_RE.search(ti.notes or "")
        for j in range(i + 1, n):
            tj = tasks[j]
            desc_j = " ".join(tj.description.lower().split())
            ref_j = (tj.source_email_ref or "").strip().lower()
            hash_j = _REF_HASH_RE.search(tj.notes or "")

            if desc_i == desc_j:
                union(i, j, "Identical task description")
            elif ref_i and ref_i == ref_j:
                union(i, j, "Same source email reference")
            elif hash_i and hash_j and hash_i.group(1) == hash_j.group(1):
                union(i, j, "Same email content fingerprint")
            else:
                tok_j = _task_tokens(tj.description)
                if len(tok_i) >= 3 and len(tok_j) >= 3:
                    jaccard = len(tok_i & tok_j) / len(tok_i | tok_j)
                    if jaccard >= 0.6:
                        union(i, j, "Similar task wording")

    buckets: dict[int, list[int]] = {}
    for idx in range(n):
        buckets.setdefault(find(idx), []).append(idx)

    groups: list[dict[str, Any]] = []
    for idxs in buckets.values():
        if len(idxs) < 2:
            continue
        group_reasons = {
            reasons[(min(a, b), max(a, b))]
            for k, a in enumerate(idxs)
            for b in idxs[k + 1 :]
            if (min(a, b), max(a, b)) in reasons
        }
        groups.append(
            {
                "reason": " • ".join(sorted(group_reasons)) or "Possible duplicate",
                "tasks": [tasks[idx] for idx in idxs],
            }
        )
    return groups


__all__ = [
    "PRIORITIES",
    "STATUSES",
    "TASK_CATEGORIES",
    "TaskNotFoundError",
    "ValidationError",
    "complete_task",
    "create_task",
    "delete_task",
    "find_possible_duplicate_groups",
    "get_overdue_tasks",
    "get_task",
    "get_task_stats",
    "get_tasks_due_soon",
    "get_tasks_due_today",
    "list_tasks",
    "reopen_task",
    "set_due_date",
    "set_notes",
    "set_priority",
    "update_task",
]
