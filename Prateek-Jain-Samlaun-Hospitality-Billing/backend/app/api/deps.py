from typing import Optional

from fastapi import Header, Request

from app.sheets.repository import SheetsRepository, get_repo


def repo() -> SheetsRepository:
    return get_repo()


def idempotency_key(
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
) -> Optional[str]:
    return idempotency_key
