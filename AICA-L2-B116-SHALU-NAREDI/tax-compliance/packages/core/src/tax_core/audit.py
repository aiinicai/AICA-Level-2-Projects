import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from tax_core.models import AuditAction, AuditEvent


async def log_audit(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID | None,
    action: AuditAction,
    entity_type: str,
    entity_id: str | None = None,
    detail: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        org_id=org_id,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        detail=detail or {},
    )
    db.add(event)
    await db.flush()
    return event