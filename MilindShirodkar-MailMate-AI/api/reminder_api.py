"""Authenticated FastAPI Reminder Service for MailMate AI (Phase 6).

Binds locally by default (127.0.0.1:8000). Never exposes email bodies or
sensitive internal state; returns only minimal reminder payloads to Tasker.
"""

from __future__ import annotations

import hmac
import os
import secrets
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Path as ApiPath, status
from pydantic import BaseModel

from database import reminder_repository as rem_repo
from database.db import ensure_db, get_setting, set_setting

_TOKEN_SETTING_KEY = "reminder_api_token"
_PLACEHOLDER_TOKEN = "replace-with-secure-random-token"


class HealthResponse(BaseModel):
    status: str
    service: str


class DueReminderPayload(BaseModel):
    """Minimal reminder payload exposed to Tasker."""

    id: int
    title: str
    message: str
    remind_at: str
    recurrence: str


class DueRemindersResponse(BaseModel):
    count: int
    reminders: list[DueReminderPayload]


class AckResponse(BaseModel):
    id: int
    status: str


def get_or_create_api_token(db_path: str | Path | None = None) -> str:
    """Return configured REMINDER_API_TOKEN or generate & persist a secure random token."""
    env_tok = os.getenv("REMINDER_API_TOKEN", "").strip()
    if env_tok and env_tok != _PLACEHOLDER_TOKEN:
        return env_tok

    ensure_db(db_path)
    stored = (get_setting(_TOKEN_SETTING_KEY, db_path=db_path) or "").strip()
    if stored and stored != _PLACEHOLDER_TOKEN:
        return stored

    generated = secrets.token_urlsafe(32)
    set_setting(_TOKEN_SETTING_KEY, generated, db_path=db_path)
    return generated


def regenerate_api_token(db_path: str | Path | None = None) -> str:
    """Generate and persist a new random API token in SQLite."""
    ensure_db(db_path)
    generated = secrets.token_urlsafe(32)
    set_setting(_TOKEN_SETTING_KEY, generated, db_path=db_path)
    return generated


def _extract_bearer(authorization: str | None) -> str:
    if not authorization:
        return ""
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return ""


def require_token(
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header()] = None,
) -> str:
    """Validate Bearer or X-API-Key token using constant-time comparison."""
    expected = get_or_create_api_token()
    provided = (x_api_key or "").strip() or _extract_bearer(authorization)
    if not provided or not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing reminder API token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return provided


app = FastAPI(
    title="MailMate AI Reminder Service",
    version="0.6.0",
    docs_url=None,
    redoc_url=None,
)


@app.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Unauthenticated local liveness check."""
    ensure_db()
    return HealthResponse(status="ok", service="mailmate-reminder-api")


@app.get("/api/reminders/due", response_model=DueRemindersResponse)
def get_due_reminders(_: Annotated[str, Depends(require_token)]) -> DueRemindersResponse:
    """Atomically claim and return due reminders (prevents duplicate notifications)."""
    claimed = rem_repo.claim_due_reminders()
    items = [
        DueReminderPayload(
            id=r.id,
            title=r.title,
            message=r.message,
            remind_at=r.remind_at.isoformat(sep=" ", timespec="seconds"),
            recurrence=r.recurrence,
        )
        for r in claimed
    ]
    return DueRemindersResponse(count=len(items), reminders=items)


@app.post("/api/reminders/{reminder_id}/ack", response_model=AckResponse)
def acknowledge_reminder(
    reminder_id: Annotated[int, ApiPath(ge=1)],
    _: Annotated[str, Depends(require_token)],
) -> AckResponse:
    """Mark a reminder as acknowledged/completed."""
    try:
        updated = rem_repo.complete_reminder(reminder_id)
    except rem_repo.ReminderNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return AckResponse(id=updated.id, status=updated.status)
