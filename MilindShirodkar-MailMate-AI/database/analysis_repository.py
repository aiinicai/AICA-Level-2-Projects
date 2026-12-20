"""Persistence for email metadata, cached AI analysis, and duplicate detection (Phase 5)."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from database.db import ensure_db, get_connection, now_iso
from database.models import ANALYSIS_TYPES, Task

DbPath = str | Path | None

_SUBJECT_PREFIX_RE = re.compile(r"^(?:(?:re|fwd?|fw)\s*:\s*)+", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")


def compute_content_fingerprint(email: dict[str, Any]) -> str:
    """Return a stable SHA-256 fingerprint of normalized sender + subject + body."""
    sender = _WHITESPACE_RE.sub(" ", str(email.get("sender", "")).strip().lower())
    subject = _SUBJECT_PREFIX_RE.sub("", str(email.get("subject", "")).strip()).lower()
    subject = _WHITESPACE_RE.sub(" ", subject)
    body = _WHITESPACE_RE.sub(" ", str(email.get("body") or email.get("summary") or "").strip().lower())
    context = _WHITESPACE_RE.sub(" ", str(email.get("thread_context") or "").strip().lower())
    raw = f"{sender}\n{subject}\n{body}\n{context}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def upsert_email_metadata(email: dict[str, Any], db_path: DbPath = None) -> int:
    """Ensure an email_metadata row exists and return its integer primary key."""
    msg_id = str(email.get("id") or "").strip()
    if not msg_id:
        raise ValueError("Email ID is required to store metadata.")

    ensure_db(db_path)
    ts = now_iso()
    labels_val = email.get("labels")
    labels_str = ",".join(labels_val) if isinstance(labels_val, (list, tuple)) else str(labels_val or "")
    is_read = 0 if email.get("is_unread") else 1

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO email_metadata (
                gmail_message_id, gmail_thread_id, sender, recipients,
                subject, snippet, received_at, labels, is_read, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(gmail_message_id) DO UPDATE SET
                gmail_thread_id = COALESCE(excluded.gmail_thread_id, email_metadata.gmail_thread_id),
                sender = COALESCE(excluded.sender, email_metadata.sender),
                recipients = COALESCE(excluded.recipients, email_metadata.recipients),
                subject = COALESCE(excluded.subject, email_metadata.subject),
                snippet = COALESCE(excluded.snippet, email_metadata.snippet),
                labels = CASE WHEN excluded.labels != '' THEN excluded.labels ELSE email_metadata.labels END,
                is_read = excluded.is_read,
                updated_at = excluded.updated_at
            """,
            (
                msg_id,
                email.get("thread_id"),
                email.get("sender"),
                email.get("recipients"),
                email.get("subject"),
                email.get("snippet") or email.get("summary"),
                None,
                labels_str,
                is_read,
                ts,
                ts,
            ),
        )
        row = conn.execute(
            "SELECT id FROM email_metadata WHERE gmail_message_id = ?",
            (msg_id,),
        ).fetchone()
    return int(row["id"])


def save_analysis(
    email: dict[str, Any],
    analysis_type: str,
    payload: dict[str, Any],
    *,
    model_name: str | None = None,
    confidence: float | None = None,
    db_path: DbPath = None,
) -> int:
    """Persist an AI analysis JSON payload with its content fingerprint."""
    if analysis_type not in ANALYSIS_TYPES:
        raise ValueError(f"Unsupported analysis_type '{analysis_type}'.")

    email_pk = upsert_email_metadata(email, db_path=db_path)
    fingerprint = compute_content_fingerprint(email)
    stored = dict(payload)
    stored["_fingerprint"] = fingerprint
    result_json = json.dumps(stored, ensure_ascii=False)

    ensure_db(db_path)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO ai_analysis (email_id, analysis_type, model_name, result_json, confidence, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (email_pk, analysis_type, model_name, result_json, confidence, now_iso()),
        )
    return int(cursor.lastrowid)


def get_cached_analysis(
    email: dict[str, Any],
    analysis_type: str,
    *,
    db_path: DbPath = None,
) -> dict[str, Any] | None:
    """Return cached analysis payload if it matches the email's current content fingerprint."""
    msg_id = str(email.get("id") or "").strip()
    if not msg_id:
        return None
    expected_fp = compute_content_fingerprint(email)

    ensure_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT a.result_json, a.model_name, a.created_at
            FROM ai_analysis a
            JOIN email_metadata e ON e.id = a.email_id
            WHERE e.gmail_message_id = ? AND a.analysis_type = ?
            ORDER BY a.id DESC
            LIMIT 1
            """,
            (msg_id, analysis_type),
        ).fetchone()

    if row is None:
        return None
    try:
        data = json.loads(row["result_json"])
    except ValueError:
        return None
    if data.get("_fingerprint") != expected_fp:
        return None
    data["_cached"] = True
    data["_cached_at"] = row["created_at"]
    if row["model_name"] and "model" not in data:
        data["model"] = row["model_name"]
    return data


def find_duplicate_tasks(
    description: str,
    email: dict[str, Any],
    *,
    db_path: DbPath = None,
) -> list[Task]:
    """Check if a matching task already exists from this email or duplicate content."""
    norm_desc = _WHITESPACE_RE.sub(" ", (description or "").strip().lower())
    msg_id = str(email.get("id") or "").strip()
    fingerprint = compute_content_fingerprint(email)

    ensure_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()

    matches: list[Task] = []
    for row in rows:
        task = Task.from_row(row)
        task_desc = _WHITESPACE_RE.sub(" ", task.description.strip().lower())
        ref = (task.source_email_ref or "").lower()
        notes = (task.notes or "").lower()
        same_desc = bool(norm_desc) and task_desc == norm_desc
        same_email = bool(msg_id) and (f"[{msg_id.lower()}]" in ref or msg_id.lower() in notes)
        same_fp = fingerprint[:12] in notes
        if same_email or same_fp or (same_desc and task.status != "Completed"):
            matches.append(task)
    return matches
