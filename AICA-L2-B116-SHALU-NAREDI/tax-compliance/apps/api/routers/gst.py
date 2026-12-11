from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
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
from tax_gst.draft import build_reply_draft
from tax_gst.models import (
    GstAllegation,
    GstMatter,
    GstReplyDraft,
    MatterStatus,
    StatuteChunk,
)
from tax_gst.retrieval import DEFAULT_STATUTE_CORPUS

from apps.api.deps import get_client_for_user
from apps.api.schemas import JobOut

router = APIRouter(prefix="/gst", tags=["gst"])


class MatterCreate(BaseModel):
    title: str
    reference_no: str | None = None
    tax_period: str | None = None


class IngestRequest(BaseModel):
    document_ids: list[UUID] = Field(min_length=1)


@router.post("/clients/{client_id}/matters", response_model=dict)
async def create_matter(
    client_id: UUID,
    payload: MatterCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    await get_client_for_user(db, user, client_id)
    matter = GstMatter(
        org_id=user.org_id,
        client_id=client_id,
        title=payload.title,
        reference_no=payload.reference_no,
        tax_period=payload.tax_period,
    )
    db.add(matter)
    await db.flush()
    return {"id": str(matter.id), "title": matter.title, "status": matter.status.value}


@router.get("/clients/{client_id}/matters")
async def list_matters(
    client_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[dict]:
    await get_client_for_user(db, user, client_id)
    rows = await db.scalars(
        select(GstMatter).where(GstMatter.org_id == user.org_id, GstMatter.client_id == client_id)
    )
    return [
        {
            "id": str(m.id),
            "title": m.title,
            "notice_type": m.notice_type,
            "reference_no": m.reference_no,
            "status": m.status.value,
        }
        for m in rows
    ]


@router.post("/matters/{matter_id}/upload")
async def upload_matter_doc(
    matter_id: UUID,
    user: Annotated[User, Depends(require_roles(UserRole.analyst, UserRole.manager, UserRole.org_admin))],
    db: Annotated[AsyncSession, Depends(get_db)],
    file: UploadFile = File(...),
    kind: str = Form("gst_notice"),
) -> dict:
    matter = await db.get(GstMatter, matter_id)
    if not matter or matter.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Matter not found")
    if kind not in {"gst_notice", "gstr_recon"}:
        raise HTTPException(status_code=422, detail="Unsupported GST document kind")
    kind_enum = DocumentKind.gst_notice if kind == "gst_notice" else DocumentKind.gstr_recon
    content = await file.read()
    key = storage_key(user.org_id, kind, file.filename or "doc.pdf")
    upload_bytes(content, key, file.content_type)
    doc = Document(
        org_id=user.org_id,
        client_id=matter.client_id,
        kind=kind_enum,
        filename=file.filename or "doc",
        storage_key=key,
        content_type=file.content_type,
    )
    db.add(doc)
    await db.flush()
    return {"document_id": str(doc.id)}


@router.post("/matters/{matter_id}/ingest", response_model=JobOut)
async def ingest_matter(
    matter_id: UUID,
    payload: IngestRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Job:
    matter = await db.get(GstMatter, matter_id)
    if not matter or matter.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Matter not found")
    documents = await db.scalars(
        select(Document).where(
            Document.id.in_(payload.document_ids),
            Document.org_id == user.org_id,
            Document.client_id == matter.client_id,
        )
    )
    document_rows = list(documents)
    if len({document.id for document in document_rows}) != len(set(payload.document_ids)):
        raise HTTPException(status_code=404, detail="One or more documents were not found for this matter")
    if any(document.kind not in {DocumentKind.gst_notice, DocumentKind.gstr_recon} for document in document_rows):
        raise HTTPException(status_code=422, detail="Documents must be GST notices or reconciliation files")
    job = Job(
        org_id=user.org_id,
        client_id=matter.client_id,
        created_by=user.id,
        job_type=JobType.gst_ingest,
        params={"document_ids": [str(document_id) for document_id in payload.document_ids], "matter_id": str(matter_id)},
    )
    db.add(job)
    await db.flush()
    await db.commit()

    from workers.tasks import run_gst_ingest

    run_gst_ingest.delay(str(job.id), str(matter_id))
    return job


@router.get("/matters/{matter_id}/allegations")
async def list_allegations(
    matter_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[dict]:
    matter = await db.get(GstMatter, matter_id)
    if not matter or matter.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Matter not found")
    rows = await db.scalars(select(GstAllegation).where(GstAllegation.matter_id == matter_id))
    return [
        {
            "id": str(a.id),
            "seq": a.seq,
            "text": a.text,
            "amount": a.amount,
            "theme": a.theme,
            "citations": a.citations,
        }
        for a in rows
    ]


@router.post("/matters/{matter_id}/draft-reply", response_model=JobOut)
async def draft_reply_job(
    matter_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Job:
    matter = await db.get(GstMatter, matter_id)
    if not matter or matter.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Matter not found")
    if matter.status == MatterStatus.locked:
        raise HTTPException(status_code=409, detail="Locked matters cannot generate a new draft")
    job = Job(
        org_id=user.org_id,
        client_id=matter.client_id,
        created_by=user.id,
        job_type=JobType.gst_draft_reply,
        params={"matter_id": str(matter_id)},
    )
    db.add(job)
    await db.flush()
    await db.commit()

    from workers.tasks import run_gst_draft_reply

    run_gst_draft_reply.delay(str(job.id), str(matter_id))
    return job


@router.post("/matters/{matter_id}/draft-reply/sync")
async def draft_reply_sync(
    matter_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    matter = await db.get(GstMatter, matter_id)
    if not matter or matter.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Matter not found")
    if matter.status == MatterStatus.locked:
        raise HTTPException(status_code=409, detail="Locked matters cannot generate a new draft")
    allegations = await db.scalars(select(GstAllegation).where(GstAllegation.matter_id == matter_id))
    alg_list = [{"seq": a.seq, "text": a.text, "amount": a.amount, "theme": a.theme} for a in allegations]
    corpus_rows = await db.scalars(select(StatuteChunk))
    corpus = [{"id": str(c.id), "act": c.act, "section": c.section, "title": c.title, "content": c.content} for c in corpus_rows]
    if not corpus:
        corpus = [{**c, "id": c["section"]} for c in DEFAULT_STATUTE_CORPUS]
    body = build_reply_draft(
        {
            "notice_type": matter.notice_type,
            "reference_no": matter.reference_no,
            "tax_period": matter.tax_period,
        },
        alg_list,
        corpus,
    )
    existing = await db.scalars(select(GstReplyDraft).where(GstReplyDraft.matter_id == matter_id))
    version = max([d.version for d in existing], default=0) + 1
    draft = GstReplyDraft(matter_id=matter_id, version=version, body_json=body, body_markdown=body["body_markdown"])
    db.add(draft)
    matter.status = MatterStatus.draft_ready
    await db.flush()
    return {"draft_id": str(draft.id), "body_markdown": body["body_markdown"], "disclaimer": body["disclaimer"]}


@router.get("/matters/{matter_id}/drafts/latest")
async def latest_draft(
    matter_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    matter = await db.get(GstMatter, matter_id)
    if not matter or matter.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Matter not found")
    drafts = await db.scalars(
        select(GstReplyDraft)
        .where(GstReplyDraft.matter_id == matter_id)
        .order_by(GstReplyDraft.version.desc())
        .limit(1)
    )
    draft = drafts.first()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    return {
        "id": str(draft.id),
        "version": draft.version,
        "locked": draft.locked,
        "body_markdown": draft.body_markdown,
        "disclaimer": (draft.body_json or {}).get("disclaimer", ""),
    }


@router.post("/matters/{matter_id}/lock")
async def lock_draft(
    matter_id: UUID,
    user: Annotated[User, Depends(require_roles(UserRole.manager, UserRole.org_admin))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    matter = await db.get(GstMatter, matter_id)
    if not matter or matter.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Matter not found")
    drafts = await db.scalars(
        select(GstReplyDraft).where(GstReplyDraft.matter_id == matter_id).order_by(GstReplyDraft.version.desc())
    )
    latest = drafts.first()
    if not latest:
        raise HTTPException(status_code=409, detail="Create a draft before locking the matter")
    latest.locked = True
    matter.status = MatterStatus.locked
    await log_audit(db, org_id=user.org_id, user_id=user.id, action=AuditAction.approve, entity_type="gst_matter", entity_id=str(matter_id))
    return {"status": matter.status.value}