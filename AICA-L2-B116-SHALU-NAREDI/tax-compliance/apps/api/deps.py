from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from tax_core.models import Client, User


async def get_client_for_user(db: AsyncSession, user: User, client_id: UUID) -> Client:
    client = await db.get(Client, client_id)
    if not client or client.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Client not found")
    return client