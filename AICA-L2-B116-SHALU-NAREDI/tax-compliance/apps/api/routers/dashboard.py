from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tax_core.auth import get_current_user
from tax_core.db import get_db
from tax_core.models import Job, JobStatus, User
from tax_gst.models import GstMatter, MatterStatus
from tax_msme.models import ExposureLine
from tax_tds.models import ReconException, ReconRun

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/alerts")
async def alerts(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    msme_exposure = await db.scalar(
        select(func.count(ExposureLine.id)).where(ExposureLine.org_id == user.org_id)
    )
    draft_gst = await db.scalar(
        select(func.count(GstMatter.id)).where(
            GstMatter.org_id == user.org_id, GstMatter.status == MatterStatus.draft_ready
        )
    )
    open_gst = await db.scalar(
        select(func.count(GstMatter.id)).where(
            GstMatter.org_id == user.org_id, GstMatter.status == MatterStatus.open
        )
    )
    pending_jobs = await db.scalar(
        select(func.count(Job.id)).where(
            Job.org_id == user.org_id, Job.status.in_([JobStatus.pending, JobStatus.running])
        )
    )
    latest_run = await db.scalar(
        select(ReconRun.id)
        .where(ReconRun.org_id == user.org_id)
        .order_by(ReconRun.created_at.desc())
        .limit(1)
    )
    recon_exc = 0
    if latest_run:
        recon_exc = (
            await db.scalar(select(func.count(ReconException.id)).where(ReconException.run_id == latest_run))
        ) or 0
    return {
        "msme_exposure_lines": msme_exposure or 0,
        "gst_draft_ready": draft_gst or 0,
        "gst_open_matters": open_gst or 0,
        "pending_jobs": pending_jobs or 0,
        "tds_recon_exceptions_latest_run": recon_exc,
    }