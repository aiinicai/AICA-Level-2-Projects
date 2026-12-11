from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tax_core.audit import log_audit
from tax_core.auth import get_current_user, require_roles
from tax_core.db import get_db
from tax_core.models import (
    AuditAction,
    Document,
    DocumentKind,
    Job,
    JobType,
    User,
    UserRole,
)
from tax_core.storage import storage_key, upload_bytes
from tax_tds.matcher import export_workbook
from tax_tds.models import ReconException, ReconRun

from apps.api.deps import get_client_for_user
from apps.api.schemas import JobOut

router = APIRouter(prefix="/tds", tags=["tds"])


class ReconStart(BaseModel):
    assessment_year: str
    document_ids: dict[str, UUID]


@router.post("/clients/{client_id}/upload/{kind}", response_model=dict)
async def upload_recon_file(
    client_id: UUID,
    kind: str,
    user: Annotated[User, Depends(require_roles(UserRole.analyst, UserRole.manager, UserRole.org_admin))],
    db: Annotated[AsyncSession, Depends(get_db)],
    file: UploadFile = File(...),
) -> dict:
    await get_client_for_user(db, user, client_id)
    kind_map = {
        "ledger": DocumentKind.ledger_tds,
        "26as": DocumentKind.form_26as,
        "ais": DocumentKind.ais_export,
        "tis": DocumentKind.tis_export,
    }
    if kind not in kind_map:
        raise HTTPException(status_code=422, detail="Unsupported TDS document kind")
    content = await file.read()
    key = storage_key(user.org_id, f"tds_{kind}", file.filename or f"{kind}.csv")
    upload_bytes(content, key, file.content_type)
    doc = Document(
        org_id=user.org_id,
        client_id=client_id,
        kind=kind_map[kind],
        filename=file.filename or f"{kind}.csv",
        storage_key=key,
        content_type=file.content_type,
        meta={"kind": kind},
    )
    db.add(doc)
    await db.flush()
    await log_audit(db, org_id=user.org_id, user_id=user.id, action=AuditAction.upload, entity_type="tds_document", entity_id=str(doc.id))
    return {"document_id": str(doc.id), "kind": kind}


@router.post("/clients/{client_id}/reconcile", response_model=JobOut)
async def start_reconcile(
    client_id: UUID,
    payload: ReconStart,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Job:
    await get_client_for_user(db, user, client_id)
    expected_kinds = {
        "ledger": DocumentKind.ledger_tds,
        "26as": DocumentKind.form_26as,
        "ais": DocumentKind.ais_export,
        "tis": DocumentKind.tis_export,
    }
    if not {"ledger", "26as"}.issubset(payload.document_ids):
        raise HTTPException(status_code=422, detail="Ledger and Form 26AS files are required")
    if not set(payload.document_ids).issubset(expected_kinds):
        raise HTTPException(status_code=422, detail="Unsupported reconciliation document kind")
    document_ids = set(payload.document_ids.values())
    documents = await db.scalars(
        select(Document).where(
            Document.id.in_(document_ids),
            Document.org_id == user.org_id,
            Document.client_id == client_id,
        )
    )
    document_rows = {document.id: document for document in documents}
    for kind, document_id in payload.document_ids.items():
        document = document_rows.get(document_id)
        if not document:
            raise HTTPException(status_code=404, detail="One or more documents were not found for this client")
        if document.kind != expected_kinds[kind]:
            raise HTTPException(status_code=422, detail=f"Document does not match the requested kind: {kind}")
    run = ReconRun(
        org_id=user.org_id,
        client_id=client_id,
        assessment_year=payload.assessment_year,
    )
    db.add(run)
    await db.flush()
    job = Job(
        org_id=user.org_id,
        client_id=client_id,
        created_by=user.id,
        job_type=JobType.tds_reconcile,
        params={
            "document_ids": {kind: str(document_id) for kind, document_id in payload.document_ids.items()},
            "run_id": str(run.id),
        },
    )
    db.add(job)
    run.job_id = job.id
    await db.flush()
    await log_audit(db, org_id=user.org_id, user_id=user.id, action=AuditAction.job_start, entity_type="tds_recon", entity_id=str(run.id))
    await db.commit()

    from workers.tasks import run_tds_reconcile

    run_tds_reconcile.delay(str(job.id), str(run.id))
    return job


@router.get("/runs/{run_id}/exceptions")
async def list_exceptions(
    run_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[dict]:
    run = await db.get(ReconRun, run_id)
    if not run or run.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Reconciliation run not found")
    rows = await db.scalars(select(ReconException).where(ReconException.run_id == run_id).limit(500))
    return [
        {
            "id": str(r.id),
            "category": r.category,
            "severity": r.severity.value,
            "description": r.description,
            "suggested_action": r.suggested_action,
        }
        for r in rows
    ]


@router.get("/runs/{run_id}/summary")
async def run_summary(
    run_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    run = await db.get(ReconRun, run_id)
    if not run or run.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Reconciliation run not found")
    return run.summary or {}


@router.get("/runs/{run_id}/export")
async def export_run(
    run_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    run = await db.get(ReconRun, run_id)
    if not run or run.org_id != user.org_id:
        return Response(status_code=404)
    rows = await db.scalars(select(ReconException).where(ReconException.run_id == run_id))
    exceptions = [
        {
            "category": r.category,
            "severity": r.severity,
            "description": r.description,
            "suggested_action": r.suggested_action,
        }
        for r in rows
    ]
    data = export_workbook(run.summary or {}, exceptions)
    await log_audit(db, org_id=user.org_id, user_id=user.id, action=AuditAction.export, entity_type="tds_recon", entity_id=str(run_id))
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="tds_recon_{run_id}.xlsx"'},
    )