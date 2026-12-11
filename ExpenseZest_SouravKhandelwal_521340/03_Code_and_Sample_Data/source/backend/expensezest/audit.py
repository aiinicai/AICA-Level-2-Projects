from __future__ import annotations

from datetime import datetime

from fastapi import Request
from sqlalchemy.orm import Session

from .models import AuditLog


def log(db: Session, action: str, *, user_id: int | None = None, report_id: int | None = None,
        detail: str = "", request: Request | None = None) -> None:
    ip = ""
    if request is not None and request.client is not None:
        ip = request.headers.get("x-forwarded-for", request.client.host or "")
    db.add(AuditLog(at=datetime.now(), user_id=user_id, report_id=report_id,
                    action=action, detail=detail[:4000], ip=ip[:60]))
