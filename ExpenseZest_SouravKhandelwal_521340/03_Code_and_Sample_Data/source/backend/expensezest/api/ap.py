"""Accounts Payable queue, exports, and claim-risk insights for reviewers."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import notifications
from ..ai import risk
from ..db import get_db
from ..models import APPROVED, PENDING_AP, ExportBatch, Report, User
from ..security import current_user, require_roles
from ..tally_export import export_file_path
from ..workflow import WorkflowError, mark_downloaded, reexport
from . import serialize as S
from .reports import problems

router = APIRouter(prefix="/api/ap")
ap_only = require_roles("ap")


@router.get("/queue")
def ap_queue(user: User = Depends(ap_only), db: Session = Depends(get_db)):
    pending = db.scalars(select(Report).where(Report.status == PENDING_AP).order_by(Report.submitted_at)).unique().all()
    ready = db.scalars(select(Report).where(Report.status == APPROVED)
                       .order_by(Report.ap_approved_at.desc())).unique().all()
    return {
        "pending": [{**S.report_summary(r), "risk": risk.report_risk(db, r).as_dict(),
                     "self": r.employee_id == user.id} for r in pending],
        "ready": [S.report_summary(r) for r in ready],
    }


@router.get("/exports")
def exports(user: User = Depends(ap_only), db: Session = Depends(get_db)):
    batches = db.scalars(select(ExportBatch).order_by(ExportBatch.created_at.desc()).limit(300)).unique().all()
    return [{"id": b.id, "code": b.batch_code, "report_id": b.report_id, "report_code": b.report.code,
             "report_title": b.report.title, "employee": b.report.employee.full_name,
             "status": b.report.status, "created_at": S.iso(b.created_at),
             "created_by": b.created_by.full_name if b.created_by else None, "is_reexport": b.is_reexport,
             "reason": b.reason, "files": b.files, "downloaded_at": S.iso(b.downloaded_at)} for b in batches]


@router.get("/exports/{batch_id}/{name}")
def download(batch_id: int, name: str, request: Request, background: BackgroundTasks,
             user: User = Depends(ap_only), db: Session = Depends(get_db)):
    batch = db.get(ExportBatch, batch_id)
    if batch is None:
        raise HTTPException(404, "Export not found.")
    try:
        path = export_file_path(batch, name)
    except FileNotFoundError:
        raise HTTPException(404, "File not found.")
    if not path.exists():
        raise HTTPException(404, "File not found.")
    mark_downloaded(db, batch, user, name, request)
    db.commit()
    background.add_task(notifications.process_outbox)
    media = "application/xml" if name.endswith(".xml") else \
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return FileResponse(path, media_type=media, filename=name)


class ReasonIn(BaseModel):
    reason: str = ""


@router.post("/reports/{report_id}/reexport")
def do_reexport(report_id: int, body: ReasonIn, request: Request, user: User = Depends(ap_only),
                db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(404, "Report not found.")
    try:
        batch = reexport(db, report, user, body.reason, request)
    except WorkflowError as exc:
        db.rollback()
        raise problems(422, exc.problems)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise problems(422, f"Export failed: {exc}")
    db.commit()
    return {"ok": True, "batch": batch.batch_code}


# ------------------------------------------------------------------ insights (AP and Admin)

@router.get("/insights")
def insights(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not (user.has_role("ap") or user.has_role("admin")):
        raise HTTPException(403, "AP or Admin access is required.")
    rows = []
    for u in db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name)).unique():
        r = risk.employee_risk(db, u)
        claims = db.scalars(select(Report).where(Report.employee_id == u.id, Report.submission_count > 0)).unique().all()
        rows.append({"user": S.user_brief(u), "branch": u.branch.name if u.branch else None,
                     "reports": len(claims), **r.as_dict()})
    rows.sort(key=lambda x: x["score"], reverse=True)
    return {"employees": rows,
            "note": "Advisory only. Scores help reviewers decide where to look; they never approve or decline "
                    "a claim. Based on claim behaviour in the last 12 months."}
