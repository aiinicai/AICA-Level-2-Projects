from __future__ import annotations

import logging
import uuid

from celery.signals import task_failure
from sqlalchemy import create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from tax_core.config import get_settings
from tax_core.models import Client, Document, DocumentKind, Job, JobStatus, JobType
from tax_core.storage import download_bytes
from tax_gst.draft import build_reply_draft
from tax_gst.ingest import (
    chunk_text,
    classify_notice,
    extract_allegations,
    extract_notice_text,
    parse_recon_file,
)
from tax_gst.models import (
    GstAllegation,
    GstChunk,
    GstMatter,
    GstReplyDraft,
    MatterStatus,
    StatuteChunk,
)
from tax_gst.retrieval import DEFAULT_STATUTE_CORPUS
from tax_msme.export import exposure_workbook, reminder_email_body
from tax_msme.matching import match_vendor, vendor_from_udyam
from tax_msme.models import (
    ExposureLine,
    IngestionBatch,
    PayableLine,
    ReminderDraft,
    Vendor,
)
from tax_msme.parsers import parse_aged_payables, parse_udyam_pdf
from tax_msme.rules import analyze_exposure
from tax_tds.matcher import export_workbook, reconcile
from tax_tds.models import ReconException, ReconRun, ReconSeverity
from tax_tds.normalizers import (
    normalize_26as,
    normalize_ais,
    normalize_ledger,
    normalize_tis,
)

from workers.celery_app import celery_app

settings = get_settings()
sync_engine = create_engine(settings.sync_database_url)
SyncSession = sessionmaker(sync_engine, class_=Session)
logger = logging.getLogger(__name__)


def _update_job(session: Session, job_id: uuid.UUID, **kwargs) -> None:
    job = session.get(Job, job_id)
    if not job:
        return
    for k, v in kwargs.items():
        setattr(job, k, v)
    session.commit()


def _mark_job_failed(job_id: uuid.UUID, failure_type: str) -> None:
    with SyncSession() as session:
        job = session.get(Job, job_id)
        if not job:
            logger.error("Cannot mark missing job %s as failed", job_id)
            return
        if job.status in (JobStatus.completed, JobStatus.failed):
            return
        job.status = JobStatus.failed
        job.message = "Processing failed. Check the source file and try again or contact support."
        job.result = {**(job.result or {}), "failure_type": failure_type}
        session.commit()


@task_failure.connect(weak=False)
def mark_failed_job_from_task(sender=None, args=None, exception=None, **_kwargs) -> None:
    task_name = getattr(sender, "name", "")
    if not task_name.startswith("workers.tasks."):
        return
    task_args = args or ()
    try:
        job_id = uuid.UUID(str(task_args[0]))
    except (IndexError, TypeError, ValueError):
        logger.error("Failed task %s did not provide a valid job ID", task_name)
        return

    failure_type = type(exception).__name__ if exception is not None else "TaskError"
    try:
        _mark_job_failed(job_id, failure_type)
    except SQLAlchemyError:
        logger.exception("Could not persist failed status for job %s", job_id)


@celery_app.task(name="workers.tasks.run_msme_ingest")
def run_msme_ingest(job_id: str, batch_id: str, payables_doc_id: str) -> dict:
    with SyncSession() as session:
        jid = uuid.UUID(job_id)
        bid = uuid.UUID(batch_id)
        doc = session.get(Document, uuid.UUID(payables_doc_id))
        job = session.get(Job, jid)
        if not doc or not job:
            raise LookupError("Job or payables document not found")
        _update_job(session, jid, status=JobStatus.running, progress=10, message="Parsing payables")
        data = download_bytes(doc.storage_key)
        mapping = (job.params or {}).get("column_mapping")
        rows, inferred = parse_aged_payables(data, doc.filename, mapping)
        batch = session.get(IngestionBatch, bid)
        if batch:
            batch.row_count = len(rows)
            batch.column_mapping = {k: v for k, v in inferred.items() if v}

        client_id = job.client_id
        org_id = job.org_id
        vendors = list(
            session.scalars(
                select(Vendor).where(Vendor.org_id == org_id, Vendor.client_id == client_id)
            ).all()
        )
        for row in rows:
            matched, conf, _ = match_vendor(row, vendors)
            pl = PayableLine(
                org_id=org_id,
                client_id=client_id,
                batch_id=bid,
                vendor_id=matched.id if matched else None,
                vendor_name_raw=row["vendor_name_raw"],
                invoice_no=row.get("invoice_no"),
                invoice_date=row.get("invoice_date"),
                due_date=row.get("due_date"),
                outstanding=row.get("outstanding", 0),
                age_days=row.get("age_days"),
                gl_account=row.get("gl_account"),
                match_confidence=conf,
            )
            session.add(pl)
        session.commit()
        _update_job(
            session,
            jid,
            status=JobStatus.completed,
            progress=100,
            message=f"Ingested {len(rows)} payable lines",
            result={"batch_id": batch_id, "rows": len(rows)},
        )
        return {"rows": len(rows)}


@celery_app.task(name="workers.tasks.run_msme_udyam_ingest")
def run_msme_udyam_ingest(job_id: str, doc_id: str, client_id: str) -> dict:
    with SyncSession() as session:
        jid = uuid.UUID(job_id)
        doc = session.get(Document, uuid.UUID(doc_id))
        job = session.get(Job, jid)
        if not doc or not job:
            raise LookupError("Job or Udyam document not found")
        _update_job(session, jid, status=JobStatus.running, progress=20)
        parsed = parse_udyam_pdf(download_bytes(doc.storage_key))
        vendor = vendor_from_udyam(job.org_id, uuid.UUID(client_id), parsed)
        session.add(vendor)
        session.commit()
        _update_job(session, jid, status=JobStatus.completed, progress=100, result={"vendor_id": str(vendor.id)})
        return {"vendor_id": str(vendor.id)}


@celery_app.task(name="workers.tasks.run_msme_analyze")
def run_msme_analyze(job_id: str, batch_id: str, analysis_id: str) -> dict:
    with SyncSession() as session:
        jid = uuid.UUID(job_id)
        job = session.get(Job, jid)
        bid = uuid.UUID(batch_id)
        aid = uuid.UUID(analysis_id)
        if not job:
            raise LookupError("Analysis job not found")
        _update_job(session, jid, status=JobStatus.running, progress=30)
        client = session.get(Client, job.client_id)
        payables = session.scalars(
            select(PayableLine).where(PayableLine.batch_id == bid, PayableLine.org_id == job.org_id)
        ).all()
        vendors = session.scalars(select(Vendor).where(Vendor.org_id == job.org_id, Vendor.client_id == job.client_id)).all()
        vendor_by_id = {str(v.id): v for v in vendors}
        rows = []
        for p in payables:
            rows.append(
                {
                    "id": p.id,
                    "vendor_id": p.vendor_id,
                    "outstanding": p.outstanding,
                    "age_days": p.age_days,
                    "invoice_date": p.invoice_date,
                    "due_date": p.due_date,
                }
            )
        exposures = analyze_exposure(rows, vendor_by_id, (client.settings if client else {}) or {})
        for ex in exposures:
            session.add(
                ExposureLine(
                    org_id=job.org_id,
                    client_id=job.client_id,
                    analysis_id=aid,
                    payable_line_id=uuid.UUID(str(ex["payable_line_id"])),
                    vendor_id=ex.get("vendor_id"),
                    days_overdue=ex["days_overdue"],
                    threshold_days=ex["threshold_days"],
                    rule_key=ex["rule_key"],
                    outstanding=ex["outstanding"],
                    indicative_disallowance=ex["indicative_disallowance"],
                    fy_label=(job.params or {}).get("fy_label"),
                )
            )
        session.commit()
        _update_job(
            session,
            jid,
            status=JobStatus.completed,
            progress=100,
            result={"exposure_count": len(exposures), "analysis_id": analysis_id},
        )
        return {"exposure_count": len(exposures)}


@celery_app.task(name="workers.tasks.run_tds_reconcile")
def run_tds_reconcile(job_id: str, run_id: str) -> dict:
    with SyncSession() as session:
        jid = uuid.UUID(job_id)
        rid = uuid.UUID(run_id)
        job = session.get(Job, jid)
        if not job:
            raise LookupError("Reconciliation job not found")
        _update_job(session, jid, status=JobStatus.running, progress=20)
        params = job.params or {}
        doc_ids = params.get("document_ids", {})
        ledger = []
        as26 = []
        ais = []
        tis = []
        for kind, did in doc_ids.items():
            doc = session.get(Document, uuid.UUID(did))
            if not doc:
                continue
            raw = download_bytes(doc.storage_key)
            if kind == "ledger":
                ledger = normalize_ledger(raw, doc.filename)
            elif kind == "26as":
                as26 = normalize_26as(raw, doc.filename)
            elif kind == "ais":
                ais = normalize_ais(raw, doc.filename)
            elif kind == "tis":
                tis = normalize_tis(raw, doc.filename)
        summary, exceptions = reconcile(ledger, as26, ais, tis)
        run = session.get(ReconRun, rid)
        if run:
            run.summary = summary
        for ex in exceptions:
            session.add(
                ReconException(
                    org_id=job.org_id,
                    run_id=rid,
                    category=ex["category"],
                    severity=ex["severity"] if isinstance(ex["severity"], ReconSeverity) else ReconSeverity.medium,
                    description=ex["description"],
                    ledger_ref=ex.get("ledger_ref", {}),
                    external_ref=ex.get("external_ref", {}),
                    suggested_action=ex.get("suggested_action"),
                )
            )
        session.commit()
        xlsx = export_workbook(summary, exceptions)
        _update_job(
            session,
            jid,
            status=JobStatus.completed,
            progress=100,
            result={"summary": summary, "run_id": run_id, "export_size": len(xlsx)},
        )
        return {"summary": summary}


@celery_app.task(name="workers.tasks.run_gst_ingest")
def run_gst_ingest(job_id: str, matter_id: str) -> dict:
    with SyncSession() as session:
        jid = uuid.UUID(job_id)
        mid = uuid.UUID(matter_id)
        job = session.get(Job, jid)
        matter = session.get(GstMatter, mid)
        if not job or not matter:
            raise LookupError("GST ingest job or matter not found")
        _update_job(session, jid, status=JobStatus.running, progress=15)
        notice_text = ""
        recon_chunks: list = []
        for did in (job.params or {}).get("document_ids", []):
            doc = session.get(Document, uuid.UUID(did))
            if not doc:
                continue
            raw = download_bytes(doc.storage_key)
            if doc.kind == DocumentKind.gst_notice:
                notice_text = extract_notice_text(raw)
                for ch in chunk_text(notice_text, "notice"):
                    session.add(
                        GstChunk(org_id=job.org_id, matter_id=mid, source=ch["source"], content=ch["content"], meta=ch.get("meta", {}))
                    )
                matter.notice_type = classify_notice(notice_text)
            elif doc.kind == DocumentKind.gstr_recon:
                for ch in parse_recon_file(raw, doc.filename):
                    session.add(
                        GstChunk(org_id=job.org_id, matter_id=mid, source=ch["source"], content=ch["content"], meta=ch.get("meta", {}))
                    )
                    recon_chunks.append(ch)
        allegations = extract_allegations(notice_text)
        for alg in allegations:
            session.add(
                GstAllegation(
                    matter_id=mid,
                    seq=alg["seq"],
                    text=alg["text"],
                    amount=alg.get("amount"),
                    theme=alg.get("theme"),
                )
            )
        if not session.scalars(select(StatuteChunk).limit(1)).first():
            for item in DEFAULT_STATUTE_CORPUS:
                session.add(StatuteChunk(**item))
        session.commit()
        _update_job(
            session,
            jid,
            status=JobStatus.completed,
            progress=100,
            result={"allegation_count": len(allegations), "matter_id": matter_id},
        )
        return {"allegations": len(allegations)}


@celery_app.task(name="workers.tasks.run_gst_draft_reply")
def run_gst_draft_reply(job_id: str, matter_id: str) -> dict:
    with SyncSession() as session:
        jid = uuid.UUID(job_id)
        mid = uuid.UUID(matter_id)
        job = session.get(Job, jid)
        matter = session.get(GstMatter, mid)
        if not job or not matter:
            raise LookupError("GST draft job or matter not found")
        if matter.status == MatterStatus.locked:
            raise LookupError("GST matter was locked before draft generation")
        _update_job(session, jid, status=JobStatus.running, progress=40)
        allegations = session.scalars(select(GstAllegation).where(GstAllegation.matter_id == mid)).all()
        corpus_rows = session.scalars(select(StatuteChunk)).all()
        corpus = [
            {"id": str(c.id), "act": c.act, "section": c.section, "title": c.title, "content": c.content}
            for c in corpus_rows
        ]
        if not corpus:
            corpus = [{**c, "id": c["section"]} for c in DEFAULT_STATUTE_CORPUS]
        chunks = session.scalars(select(GstChunk).where(GstChunk.matter_id == mid)).all()
        draft_body = build_reply_draft(
            {
                "notice_type": matter.notice_type,
                "reference_no": matter.reference_no,
                "tax_period": matter.tax_period,
            },
            [{"seq": a.seq, "text": a.text, "amount": a.amount, "theme": a.theme} for a in allegations],
            corpus,
            [{"content": c.content} for c in chunks],
        )
        for i, sec in enumerate(draft_body["point_wise"]):
            alg = allegations[i] if i < len(allegations) else None
            if alg:
                alg.citations = sec["citations"]
        existing = session.scalars(select(GstReplyDraft).where(GstReplyDraft.matter_id == mid)).all()
        version = max([d.version for d in existing], default=0) + 1
        draft = GstReplyDraft(
            matter_id=mid,
            version=version,
            body_json=draft_body,
            body_markdown=draft_body["body_markdown"],
        )
        session.add(draft)
        matter.status = MatterStatus.draft_ready
        session.commit()
        _update_job(session, jid, status=JobStatus.completed, progress=100, result={"draft_id": str(draft.id)})
        return {"draft_id": str(draft.id)}