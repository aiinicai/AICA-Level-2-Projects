from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.schemas import JobOut
from tax_core.auth import get_current_user
from tax_core.db import get_db
from tax_core.models import Job, User

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobOut)
async def get_job(
    job_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Job:
    job = await db.get(Job, job_id)
    if not job or job.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("", response_model=list[JobOut])
async def list_jobs(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    client_id: UUID | None = None,
) -> list[Job]:
    q = select(Job).where(Job.org_id == user.org_id).order_by(Job.created_at.desc()).limit(50)
    if client_id:
        q = q.where(Job.client_id == client_id)
    rows = await db.scalars(q)
    return list(rows)