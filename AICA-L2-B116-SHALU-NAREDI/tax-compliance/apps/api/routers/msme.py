import uuid
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from tax_core.audit import log_audit
from tax_core.auth import get_current_user, require_roles
from tax_core.db import get_db
from tax_core.models import (
    AuditAction,
    Document,
    DocumentKind,
    Job,
    JobStatus,
    JobType,
    User,
    UserRole,
)
from tax_core.storage import storage_key, upload_bytes
from tax_msme.export import exposure_workbook, reminder_email_body
from tax_msme.models import (
    ExposureLine,
    IngestionBatch,
    PayableLine,
    ReminderDraft,
    ReminderStatus,
    Vendor,
)
from tax_msme.parsers import infer_column_mapping

from apps.api.deps import get_client_for_user
from apps.api.schemas import JobOut

router = APIRouter(prefix="/msme", tags=["msme"])


class MsmeDashboard(BaseModel):
    total_msme_overdue: float
    exposure_count: int
    indicative_disallowance: float
    vendor_count: int


class ReminderApprove(BaseModel):
    reminder_id: UUID
    recipient_email: str | None = None


@router.get("/clients/{client_id}/dashboard", response_model=MsmeDashboard)
async def dashboard(
    client_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MsmeDashboard:
    await get_client_for_user(db, user, client_id)
    agg = await db.execute(
        select(
            func.count(ExposureLine.id),
            func.coalesce(func.sum(ExposureLine.outstanding), 0),
            func.coalesce(func.sum(ExposureLine.indicative_disallowance), 0),
        ).where(ExposureLine.org_id == user.org_id, ExposureLine.client_id == client_id)
    )
    count, total_od, dis = agg.one()
    vc = await db.scalar(
        select(func.count(Vendor.id)).where(
            Vendor.org_id == user.org_id, Vendor.client_id == client_id, Vendor.is_msme.is_(True)
        )
    )
    return MsmeDashboard(
        total_msme_overdue=float(total_od or 0),
        exposure_count=int(count or 0),
        indicative_disallowance=float(dis or 0),
        vendor_count=int(vc or 0),
    )


@router.post("/clients/{client_id}/upload/payables", response_model=JobOut)
async def upload_payables(
    client_id: UUID,
    user: Annotated[User, Depends(require_roles(UserRole.analyst, UserRole.manager, UserRole.org_admin))],
    db: Annotated[AsyncSession, Depends(get_db)],
    file: UploadFile = File(...),
    column_mapping_json: str | None = Form(None),
) -> Job:
    await get_client_for_user(db, user, client_id)
    content = await file.read()
    import json

    mapping = json.loads(column_mapping_json) if column_mapping_json else None
    if mapping is None:
        import io

        import pandas as pd

        ext = (file.filename or "data.csv").lower()
        if ext.endswith((".xlsx", ".xls")):
            cols = list(pd.read_excel(io.BytesIO(content), nrows=0).columns)
        else:
            cols = list(pd.read_csv(io.BytesIO(content), nrows=0).columns)
        mapping = {k: v for k, v in infer_column_mapping(cols).items() if v}

    key = storage_key(user.org_id, "aged_payables", file.filename or "payables.csv")
    upload_bytes(content, key, file.content_type)

    batch = IngestionBatch(org_id=user.org_id, client_id=client_id, column_mapping=mapping)
    db.add(batch)
    await db.flush()

    doc = Document(
        org_id=user.org_id,
        client_id=client_id,
        kind=DocumentKind.aged_payables,
        filename=file.filename or "payables.csv",
        storage_key=key,
        content_type=file.content_type,
    )
    db.add(doc)
    await db.flush()

    job = Job(
        org_id=user.org_id,
        client_id=client_id,
        created_by=user.id,
        job_type=JobType.msme_ingest,
        params={"column_mapping": mapping, "batch_id": str(batch.id)},
    )
    db.add(job)
    batch.job_id = job.id
    await db.flush()

    await log_audit(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action=AuditAction.upload,
        entity_type="msme_payables",
        entity_id=str(batch.id),
    )
    await db.commit()

    from workers.tasks import run_msme_ingest

    run_msme_ingest.delay(str(job.id), str(batch.id), str(doc.id))
    return job


@router.post("/clients/{client_id}/upload/udyam", response_model=JobOut)
async def upload_udyam(
    client_id: UUID,
    user: Annotated[User, Depends(require_roles(UserRole.analyst, UserRole.manager, UserRole.org_admin))],
    db: Annotated[AsyncSession, Depends(get_db)],
    file: UploadFile = File(...),
) -> Job:
    await get_client_for_user(db, user, client_id)
    content = await file.read()
    key = storage_key(user.org_id, "udyam", file.filename or "udyam.pdf")
    upload_bytes(content, key, file.content_type)
    doc = Document(
        org_id=user.org_id,
        client_id=client_id,
        kind=DocumentKind.udyam_certificate,
        filename=file.filename or "udyam.pdf",
        storage_key=key,
        content_type=file.content_type,
    )
    db.add(doc)
    job = Job(
        org_id=user.org_id,
        client_id=client_id,
        created_by=user.id,
        job_type=JobType.msme_ingest,
        status=JobStatus.pending,
    )
    db.add(job)
    await db.flush()
    await db.commit()

    from workers.tasks import run_msme_udyam_ingest

    run_msme_udyam_ingest.delay(str(job.id), str(doc.id), str(client_id))
    return job


@router.post("/clients/{client_id}/analyze", response_model=JobOut)
async def analyze(
    client_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    batch_id: UUID = Query(...),
    fy_label: str | None = Query(None),
) -> Job:
    await get_client_for_user(db, user, client_id)
    batch = await db.get(IngestionBatch, batch_id)
    if not batch or batch.org_id != user.org_id or batch.client_id != client_id:
        raise HTTPException(status_code=404, detail="Ingestion batch not found")
    analysis_id = uuid.uuid4()
    job = Job(
        org_id=user.org_id,
        client_id=client_id,
        created_by=user.id,
        job_type=JobType.msme_analyze,
        params={"batch_id": str(batch_id), "fy_label": fy_label, "analysis_id": str(analysis_id)},
    )
    db.add(job)
    await db.flush()
    await db.commit()

    from workers.tasks import run_msme_analyze

    run_msme_analyze.delay(str(job.id), str(batch_id), str(analysis_id))
    return job


@router.get("/clients/{client_id}/exposures")
async def list_exposures(
    client_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    analysis_id: UUID | None = None,
) -> list[dict]:
    await get_client_for_user(db, user, client_id)
    q = select(ExposureLine).where(ExposureLine.org_id == user.org_id, ExposureLine.client_id == client_id)
    if analysis_id:
        q = q.where(ExposureLine.analysis_id == analysis_id)
    rows = await db.scalars(q.limit(500))
    return [
        {
            "id": str(r.id),
            "vendor_id": str(r.vendor_id) if r.vendor_id else None,
            "days_overdue": r.days_overdue,
            "threshold_days": r.threshold_days,
            "outstanding": r.outstanding,
            "indicative_disallowance": r.indicative_disallowance,
            "analysis_id": str(r.analysis_id),
        }
        for r in rows
    ]


@router.get("/clients/{client_id}/vendors")
async def list_vendors(
    client_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[dict]:
    await get_client_for_user(db, user, client_id)
    rows = await db.scalars(select(Vendor).where(Vendor.org_id == user.org_id, Vendor.client_id == client_id))
    return [
        {
            "id": str(v.id),
            "name": v.name,
            "pan": v.pan,
            "is_msme": v.is_msme,
            "category": v.category.value,
            "udyam_number": v.udyam_number,
        }
        for v in rows
    ]


@router.get("/clients/{client_id}/exceptions")
async def match_exceptions(
    client_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    batch_id: UUID,
) -> list[dict]:
    await get_client_for_user(db, user, client_id)
    rows = await db.scalars(
        select(PayableLine).where(
            PayableLine.org_id == user.org_id,
            PayableLine.client_id == client_id,
            PayableLine.batch_id == batch_id,
            (PayableLine.match_confidence.is_(None)) | (PayableLine.match_confidence < 0.85),
        )
    )
    return [
        {
            "payable_line_id": str(p.id),
            "vendor_name_raw": p.vendor_name_raw,
            "match_confidence": p.match_confidence,
            "outstanding": p.outstanding,
        }
        for p in rows
    ]


@router.post("/clients/{client_id}/reminders/draft")
async def draft_reminder(
    client_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    analysis_id: UUID = Query(...),
) -> dict:
    client = await get_client_for_user(db, user, client_id)
    exposures = await db.scalars(
        select(ExposureLine).where(
            ExposureLine.org_id == user.org_id,
            ExposureLine.client_id == client_id,
            ExposureLine.analysis_id == analysis_id,
        )
    )
    vendor_ids = {e.vendor_id for e in exposures if e.vendor_id}
    vendors = {}
    if vendor_ids:
        vrows = await db.scalars(select(Vendor).where(Vendor.id.in_(vendor_ids)))
        vendors = {v.id: v for v in vrows}
    lines = []
    for e in exposures:
        v = vendors.get(e.vendor_id)
        lines.append(
            {
                "vendor_name": v.name if v else "Unknown",
                "outstanding": e.outstanding,
                "days_overdue": e.days_overdue,
                "threshold_days": e.threshold_days,
            }
        )
    subject, body = reminder_email_body(client.name, lines)
    draft = ReminderDraft(
        org_id=user.org_id,
        client_id=client_id,
        analysis_id=analysis_id,
        subject=subject,
        body=body,
        status=ReminderStatus.draft,
    )
    db.add(draft)
    await db.flush()
    await log_audit(db, org_id=user.org_id, user_id=user.id, action=AuditAction.email_draft, entity_type="msme_reminder", entity_id=str(draft.id))
    return {"id": str(draft.id), "subject": subject, "body": body, "status": draft.status.value}


@router.post("/clients/{client_id}/reminders/send")
async def send_reminder(
    client_id: UUID,
    payload: ReminderApprove,
    user: Annotated[User, Depends(require_roles(UserRole.manager, UserRole.org_admin))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    await get_client_for_user(db, user, client_id)
    draft = await db.get(ReminderDraft, payload.reminder_id)
    if not draft or draft.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Reminder draft not found")
    if draft.status != ReminderStatus.approved:
        raise HTTPException(status_code=409, detail="Reminder must be approved before sending")
    to = payload.recipient_email or draft.recipient_email
    if not to:
        raise HTTPException(status_code=422, detail="Recipient email is required")
    from apps.api.email_service import send_email

    sent = send_email(to, draft.subject, draft.body)
    if not sent:
        raise HTTPException(
            status_code=503,
            detail="Email sending is disabled or SMTP is not configured",
        )
    if sent:
        draft.status = ReminderStatus.sent
    await log_audit(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action=AuditAction.export,
        entity_type="msme_reminder_sent",
        entity_id=str(draft.id),
        detail={"recipient": to, "smtp_sent": sent},
    )
    return {"id": str(draft.id), "status": draft.status.value, "smtp_sent": sent}


@router.post("/clients/{client_id}/reminders/approve")
async def approve_reminder(
    client_id: UUID,
    payload: ReminderApprove,
    user: Annotated[User, Depends(require_roles(UserRole.manager, UserRole.org_admin))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    await get_client_for_user(db, user, client_id)
    draft = await db.get(ReminderDraft, payload.reminder_id)
    if not draft or draft.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Reminder draft not found")
    draft.status = ReminderStatus.approved
    if payload.recipient_email:
        draft.recipient_email = payload.recipient_email
    await log_audit(db, org_id=user.org_id, user_id=user.id, action=AuditAction.approve, entity_type="msme_reminder", entity_id=str(draft.id))
    return {"id": str(draft.id), "status": draft.status.value}


@router.get("/clients/{client_id}/export/{analysis_id}")
async def export_exposure(
    client_id: UUID,
    analysis_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await get_client_for_user(db, user, client_id)
    exposures = await db.scalars(
        select(ExposureLine).where(
            ExposureLine.org_id == user.org_id,
            ExposureLine.client_id == client_id,
            ExposureLine.analysis_id == analysis_id,
        )
    )
    exp_list = [
        {
            "vendor_id": e.vendor_id,
            "days_overdue": e.days_overdue,
            "threshold_days": e.threshold_days,
            "outstanding": e.outstanding,
            "indicative_disallowance": e.indicative_disallowance,
            "rule_key": e.rule_key,
        }
        for e in exposures
    ]
    vendor_ids = {e["vendor_id"] for e in exp_list if e["vendor_id"]}
    vmap = {}
    if vendor_ids:
        vrows = await db.scalars(select(Vendor).where(Vendor.id.in_(vendor_ids)))
        vmap = {str(v.id): {"name": v.name, "category": v.category.value} for v in vrows}
    data = exposure_workbook(exp_list, vmap)
    await log_audit(db, org_id=user.org_id, user_id=user.id, action=AuditAction.export, entity_type="msme_exposure", entity_id=str(analysis_id))
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="msme_43bh_{analysis_id}.xlsx"'},
    )