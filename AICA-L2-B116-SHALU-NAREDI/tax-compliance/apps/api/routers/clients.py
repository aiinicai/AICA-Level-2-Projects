from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.schemas import ClientCreate, ClientOut
from tax_core.audit import log_audit
from tax_core.auth import get_current_user, require_roles
from tax_core.db import get_db
from tax_core.models import AuditAction, Client, User, UserRole

router = APIRouter(prefix="/clients", tags=["clients"])


@router.get("", response_model=list[ClientOut])
async def list_clients(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[Client]:
    rows = await db.scalars(select(Client).where(Client.org_id == user.org_id).order_by(Client.name))
    return list(rows)


@router.post("", response_model=ClientOut)
async def create_client(
    payload: ClientCreate,
    user: Annotated[User, Depends(require_roles(UserRole.org_admin, UserRole.manager, UserRole.analyst))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Client:
    client = Client(org_id=user.org_id, **payload.model_dump())
    db.add(client)
    await log_audit(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action=AuditAction.create,
        entity_type="client",
        entity_id=str(client.id),
        detail={"name": client.name},
    )
    await db.flush()
    return client


@router.get("/{client_id}", response_model=ClientOut)
async def get_client(
    client_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Client:
    client = await db.get(Client, client_id)
    if not client or client.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Client not found")
    return client