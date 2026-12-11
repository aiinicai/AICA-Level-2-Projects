from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tax_core.auth import require_roles
from tax_core.retention import retention_cutoff
from tax_core.db import get_db
from tax_core.models import AuditEvent, User, UserRole

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/events")
async def list_audit_events(
    user: Annotated[User, Depends(require_roles(UserRole.org_admin, UserRole.manager, UserRole.platform_admin))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = 100,
) -> list[dict]:
    rows = await db.scalars(
        select(AuditEvent).where(AuditEvent.org_id == user.org_id).order_by(AuditEvent.created_at.desc()).limit(limit)
    )
    return [
        {
            "id": str(e.id),
            "action": e.action.value,
            "entity_type": e.entity_type,
            "entity_id": e.entity_id,
            "detail": e.detail,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in rows
    ]


@router.get("/retention-policy")
async def retention_policy(
    user: Annotated[User, Depends(require_roles(UserRole.org_admin, UserRole.platform_admin))],
) -> dict:
    return {
        "cutoff_utc": retention_cutoff().isoformat(),
        "message": "Documents older than retention cutoff may be purged per org policy.",
    }