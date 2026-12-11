"""Reports, line items, receipts (with AI reading), approvals and attachments."""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import audit, notifications
from ..ai import risk, service
from ..db import SessionLocal, get_db
from ..duplicates import check_report, normalize_invoice
from ..models import (
    DRAFT, EDITABLE_STATUSES, PENDING_AP, PENDING_MANAGER, Attachment, AuditLog, ExpenseType, ExportBatch,
    LineItem, Report, ReportComment, User,
)
from ..policy import to_decimal
from ..security import current_user
from ..settings_store import base_currency, org_profile
from ..storage import UploadError, attachment_path, save_upload
from ..tally_export import default_narration
from ..workflow import (
    WorkflowError, ap_decide, can_ap_review, can_manager_review, manager_decide, reevaluate,
    submission_problems, submit,
)
from . import serialize as S

router = APIRouter(prefix="/api")


def problems(status: int, items: list[str] | str):
    return HTTPException(status, {"problems": [items] if isinstance(items, str) else items})


# ------------------------------------------------------------------ access helpers

def can_view(report: Report, user: User) -> bool:
    if report.employee_id == user.id or user.has_role("ap") or user.has_role("admin"):
        return True
    return report.employee.manager_id == user.id and report.submission_count > 0


def can_view_attachments(report: Report, user: User) -> bool:
    """Attachments: owner, the owner's Manager (after submission) and AP. Admin sees report data only."""
    if report.employee_id == user.id or user.has_role("ap"):
        return True
    return report.employee.manager_id == user.id and report.submission_count > 0


def can_see_risk(report: Report, user: User) -> bool:
    """Risk is advisory for reviewers only; employees never see their own score."""
    if report.employee_id == user.id:
        return False
    return user.has_role("ap") or user.has_role("admin") or report.employee.manager_id == user.id


def get_report(db: Session, report_id: int, user: User) -> Report:
    report = db.get(Report, report_id)
    if report is None or not can_view(report, user):
        raise HTTPException(404, "Report not found.")
    return report


def get_editable(db: Session, report_id: int, user: User) -> Report:
    report = get_report(db, report_id, user)
    if report.employee_id != user.id:
        raise HTTPException(403, "Only the employee can edit this report.")
    if report.status not in EDITABLE_STATUSES:
        raise HTTPException(403, f"A report in status '{report.status}' cannot be edited.")
    return report


def _line(report: Report, line_id: int) -> LineItem:
    line = next((li for li in report.lines if li.id == line_id), None)
    if line is None:
        raise HTTPException(404, "Line not found.")
    return line


# ------------------------------------------------------------------ reference

@router.get("/expense-types")
def expense_types(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ExpenseType).where(ExpenseType.active.is_(True))
                      .order_by(ExpenseType.sort_order, ExpenseType.name))
    return [{"id": t.id, "name": t.name, "description": t.description, "fields": t.fields} for t in rows]


# ------------------------------------------------------------------ lists

@router.get("/reports")
def my_reports(user: User = Depends(current_user), db: Session = Depends(get_db)):
    reports = db.scalars(select(Report).where(Report.employee_id == user.id)
                         .order_by(Report.created_at.desc())).unique().all()
    return [S.report_summary(r) for r in reports]


class TitleIn(BaseModel):
    title: str


@router.post("/reports")
def create_report(body: TitleIn, request: Request, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    title = body.title.strip()
    if not title:
        raise problems(422, "Please enter a report title.")
    report = Report(employee_id=user.id, branch_id=user.branch_id, title=title[:200], status=DRAFT,
                    created_at=datetime.now())
    db.add(report)
    db.flush()
    audit.log(db, "report_created", user_id=user.id, report_id=report.id, detail=f"Title: {title}",
              request=request)
    db.commit()
    return S.report_summary(report)


@router.get("/approvals")
def approvals(user: User = Depends(current_user), db: Session = Depends(get_db)):
    team_ids = list(db.scalars(select(User.id).where(User.manager_id == user.id, User.id != user.id)))
    if not team_ids:
        return {"pending": [], "history": []}
    pending = db.scalars(select(Report).where(Report.employee_id.in_(team_ids), Report.status == PENDING_MANAGER)
                         .order_by(Report.submitted_at)).unique().all()
    history = db.scalars(select(Report).where(Report.employee_id.in_(team_ids), Report.submission_count > 0,
                                              Report.status != PENDING_MANAGER)
                         .order_by(Report.updated_at.desc()).limit(100)).unique().all()
    return {"pending": [{**S.report_summary(r), "risk": risk.report_risk(db, r).as_dict()} for r in pending],
            "history": [S.report_summary(r) for r in history]}


# ------------------------------------------------------------------ report detail

@router.get("/reports/{report_id}")
def view_report(report_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    report = get_report(db, report_id, user)
    editable = report.employee_id == user.id and report.status in EDITABLE_STATUSES
    if editable:
        reevaluate(db, report)
        db.commit()
    dups = check_report(db, report)
    probs = submission_problems(db, report) if editable and report.lines else []
    if editable:
        db.commit()
    comments = db.scalars(select(ReportComment).where(ReportComment.report_id == report.id)
                          .order_by(ReportComment.at)).unique().all()
    trail = db.scalars(select(AuditLog).where(AuditLog.report_id == report.id)
                       .order_by(AuditLog.at, AuditLog.id)).unique().all()
    batches = db.scalars(select(ExportBatch).where(ExportBatch.report_id == report.id)
                         .order_by(ExportBatch.created_at)).unique().all()
    show_files = can_view_attachments(report, user)
    lines = []
    for li in report.lines:
        d = S.line(li, dups[li.id])
        if not show_files:
            d["attachment"] = d["exception_attachment"] = None
        if not can_see_risk(report, user):
            d["ai"] = {"predicted_type_id": li.predicted_type_id, "confidence": li.predicted_confidence}
        else:
            receipt = (li.attachment.analysis.get("fields") if li.attachment else None) or {}
            d["ai"]["receipt_amount"] = receipt.get("amount")
            d["ai"]["receipt_currency"] = receipt.get("currency")
            d["ai"]["receipt_date"] = receipt.get("invoice_date")
        lines.append(d)
    out = {
        **S.report_summary(report),
        "employee": {**S.user_brief(report.employee),
                     "manager": report.employee.manager.full_name if report.employee.manager else None},
        "narration": report.narration,
        "lines": lines,
        "editable": editable,
        "problems": probs,
        "comments": [{"stage": c.stage, "decision": c.decision, "text": c.text, "at": S.iso(c.at),
                      "user": c.user.full_name if c.user else None} for c in comments],
        "trail": [{"at": S.iso(a.at), "action": a.action, "detail": a.detail,
                   "user": a.user.full_name if a.user else None} for a in trail],
        "batches": [{"id": b.id, "code": b.batch_code, "created_at": S.iso(b.created_at),
                     "is_reexport": b.is_reexport, "reason": b.reason, "files": b.files,
                     "downloaded_at": S.iso(b.downloaded_at)} for b in batches] if user.has_role("ap") else [],
        "can": {
            "edit": editable, "submit": editable and bool(report.lines),
            "manager_review": can_manager_review(report, user),
            "ap_review": can_ap_review(db, report, user),
            "reexport": user.has_role("ap") and report.status in ("Approved", "Exported"),
            "view_files": show_files,
        },
        "default_narration": default_narration(db, report) if report.lines else "",
    }
    if can_see_risk(report, user):
        out["risk"] = risk.report_risk(db, report).as_dict()
        out["employee_risk"] = risk.employee_risk(db, report.employee).as_dict()
    return out


@router.patch("/reports/{report_id}")
def rename_report(report_id: int, body: TitleIn, request: Request, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    report = get_editable(db, report_id, user)
    title = body.title.strip()
    if not title:
        raise problems(422, "Please enter a report title.")
    if title != report.title:
        audit.log(db, "report_edited", user_id=user.id, report_id=report.id, request=request,
                  detail=f"Title: '{report.title}' -> '{title}'")
        report.title = title[:200]
        report.updated_at = datetime.now()
        db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ receipts (AI)

@router.post("/receipts/analyze")
async def analyze_receipt(request: Request, file: UploadFile = File(...), user: User = Depends(current_user),
                          db: Session = Depends(get_db)):
    try:
        att = await save_upload(db, file, kind="receipt", user_id=user.id)
    except UploadError as exc:
        db.rollback()
        raise problems(422, str(exc))
    result = service.analyze_attachment(db, att)
    audit.log(db, "attachment_uploaded", user_id=user.id, request=request,
              detail=f"Receipt '{att.original_name}' ({att.size} bytes, sha256 {att.sha256[:12]}); "
                     f"AI read {len(result['text'])} characters")
    db.commit()
    return {"attachment": S.attachment(att), **{k: v for k, v in result.items() if k != "text"},
            "text_preview": result["text"][:1500]}


@router.get("/receipts/{attachment_id}/type-fields")
def receipt_type_fields(attachment_id: int, expense_type_id: int, user: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    att = db.get(Attachment, attachment_id)
    if att is None or att.uploaded_by_id != user.id:
        raise HTTPException(404, "Receipt not found.")
    return service.type_field_suggestions(db, att, expense_type_id)


# ------------------------------------------------------------------ line items

class LineIn(BaseModel):
    expense_type_id: int | None = None
    expense_date: str | None = None
    invoice_number: str = ""
    invoice_date: str | None = None
    currency: str = ""
    amount: str | None = None
    exchange_rate: str | None = None
    purpose: str = ""
    extra: dict[str, str] = {}
    attachment_id: int | None = None


def _parse_date(value: str | None, label: str, errors: list[str]) -> date | None:
    if not value:
        return None
    try:
        d = date.fromisoformat(value)
    except ValueError:
        errors.append(f"{label} is not a valid date.")
        return None
    if d > date.today():
        errors.append(f"{label} cannot be in the future.")
    return d


def _snapshot(line: LineItem) -> dict:
    return {
        "type": line.expense_type.name if line.expense_type else None,
        "expense_date": str(line.expense_date) if line.expense_date else None,
        "invoice_number": line.invoice_number,
        "invoice_date": str(line.invoice_date) if line.invoice_date else None,
        "currency": line.currency, "amount": str(line.amount) if line.amount is not None else None,
        "exchange_rate": str(line.exchange_rate) if line.exchange_rate is not None else None,
        "purpose": line.purpose, "extra": line.extra,
    }


def _save_line(request: Request, db: Session, report: Report, line: LineItem | None, user: User,
               body: LineIn) -> LineItem:
    errors: list[str] = []
    org = org_profile(db)
    base = org["base_currency"]
    is_new = line is None
    before = None if is_new else _snapshot(line)
    if is_new:
        line = LineItem(report_id=report.id, created_at=datetime.now())

    et = db.get(ExpenseType, body.expense_type_id) if body.expense_type_id else None
    if body.expense_type_id and (et is None or not et.active):
        errors.append("Choose a valid expense type.")
    line.expense_type_id = et.id if et else None
    line.expense_type = et
    line.expense_date = _parse_date(body.expense_date, "Expense date", errors)
    line.invoice_number = body.invoice_number.strip()[:100]
    line.invoice_norm = normalize_invoice(line.invoice_number)
    line.invoice_date = _parse_date(body.invoice_date, "Invoice date", errors)
    currency = (body.currency or base).upper()
    if currency not in org["currencies"]:
        errors.append(f"Currency {currency} is not enabled. Allowed: {', '.join(org['currencies'])}.")
    line.currency = currency
    amount = to_decimal(body.amount)
    if body.amount and amount is None:
        errors.append("Amount is not a valid number.")
    if amount is not None and amount <= 0:
        errors.append("Amount must be greater than zero.")
    line.amount = amount.quantize(Decimal("0.01")) if amount is not None else None
    foreign = currency != base
    rate = to_decimal(body.exchange_rate) if foreign else None
    if foreign and body.exchange_rate and (rate is None or rate <= 0):
        errors.append("Exchange rate is not a valid number.")
        rate = None
    line.exchange_rate = rate
    if line.amount is not None:
        line.amount_base = (line.amount * rate).quantize(Decimal("0.01")) if foreign and rate else (
            None if foreign else line.amount)
    else:
        line.amount_base = None
    line.purpose = body.purpose.strip()[:2000]
    extra = {}
    if et:
        for f in et.fields:
            key = f["key"]
            val = str(body.extra.get(key, "")).strip()
            if f.get("type") == "number" and val and to_decimal(val) is None:
                errors.append(f"{f.get('label', key)} must be a number.")
            if f.get("type") in ("select", "yesno") and val:
                opts = f.get("options") or (["Yes", "No"] if f.get("type") == "yesno" else [])
                if opts and val not in opts:
                    errors.append(f"{f.get('label', key)} has an invalid value.")
            extra[key] = val
    line.extra_json = json.dumps(extra)

    if body.attachment_id and body.attachment_id != line.attachment_id:
        att = db.get(Attachment, body.attachment_id)
        in_use = db.scalar(select(LineItem.id).where(LineItem.attachment_id == body.attachment_id,
                                                     LineItem.id != (line.id or 0)).limit(1))
        if att is None or att.uploaded_by_id != user.id or att.kind != "receipt" or in_use:
            errors.append("The receipt could not be attached. Please upload it again.")
        else:
            line.attachment_id = att.id
            line.attachment = att
            analysis = att.analysis
            line.receipt_text = analysis.get("text", "")
            preds = analysis.get("predictions") or []
            line.predicted_type_id = preds[0]["type_id"] if preds else None
            line.predicted_confidence = preds[0]["confidence"] if preds else None
            line.predicted_fields_json = json.dumps(analysis.get("fields") or {})
    if errors:
        db.rollback()
        raise problems(422, errors)

    line.updated_at = datetime.now()
    if is_new:
        db.add(line)
        report.lines.append(line)
    db.flush()
    after = _snapshot(line)
    if is_new:
        audit.log(db, "line_added", user_id=user.id, report_id=report.id, request=request, detail=json.dumps(after))
    else:
        changes = {k: [before[k], after[k]] for k in after if before.get(k) != after[k]}
        audit.log(db, "line_edited", user_id=user.id, report_id=report.id, request=request,
                  detail=f"Line {line.id}: {json.dumps(changes)}")
    if line.predicted_type_id and line.expense_type_id and line.predicted_type_id != line.expense_type_id:
        audit.log(db, "ai_type_overridden", user_id=user.id, report_id=report.id, request=request,
                  detail=f"Line {line.id}: predicted type {line.predicted_type_id} "
                         f"({line.predicted_confidence:.0%}), chosen {line.expense_type_id}")
    report.updated_at = datetime.now()
    reevaluate(db, report)
    db.commit()
    return line


@router.post("/reports/{report_id}/lines")
def add_line(report_id: int, body: LineIn, request: Request, background: BackgroundTasks,
             user: User = Depends(current_user), db: Session = Depends(get_db)):
    report = get_editable(db, report_id, user)
    line = _save_line(request, db, report, None, user, body)
    background.add_task(service.maybe_retrain, SessionLocal)
    return {"ok": True, "id": line.id}


@router.put("/reports/{report_id}/lines/{line_id}")
def update_line(report_id: int, line_id: int, body: LineIn, request: Request, background: BackgroundTasks,
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    report = get_editable(db, report_id, user)
    _save_line(request, db, report, _line(report, line_id), user, body)
    background.add_task(service.maybe_retrain, SessionLocal)
    return {"ok": True, "id": line_id}


@router.delete("/reports/{report_id}/lines/{line_id}")
def delete_line(report_id: int, line_id: int, request: Request, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    report = get_editable(db, report_id, user)
    line = _line(report, line_id)
    audit.log(db, "line_deleted", user_id=user.id, report_id=report.id, request=request,
              detail=json.dumps(_snapshot(line)))
    report.lines.remove(line)
    db.delete(line)
    report.updated_at = datetime.now()
    db.flush()
    reevaluate(db, report)
    db.commit()
    return {"ok": True}


@router.post("/reports/{report_id}/lines/{line_id}/exception")
async def upload_exception(report_id: int, line_id: int, request: Request, file: UploadFile = File(...),
                           user: User = Depends(current_user), db: Session = Depends(get_db)):
    report = get_editable(db, report_id, user)
    line = _line(report, line_id)
    try:
        att = await save_upload(db, file, kind="approval", user_id=user.id)
    except UploadError as exc:
        db.rollback()
        raise problems(422, str(exc))
    line.exception_attachment_id = att.id
    line.updated_at = datetime.now()
    audit.log(db, "attachment_uploaded", user_id=user.id, report_id=report.id, request=request,
              detail=f"Approval email '{att.original_name}' for line {line.id}")
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ workflow actions

@router.post("/reports/{report_id}/submit")
def submit_report(report_id: int, request: Request, background: BackgroundTasks,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    report = get_editable(db, report_id, user)
    try:
        submit(db, report, user, request)
    except WorkflowError as exc:
        db.commit()  # keep refreshed policy status
        raise problems(422, exc.problems)
    db.commit()
    background.add_task(notifications.process_outbox)
    return {"ok": True, "status": report.status}


class DecisionIn(BaseModel):
    decision: str  # approve | decline
    comment: str = ""
    narration: str = ""


@router.post("/reports/{report_id}/manager")
def manager_action(report_id: int, body: DecisionIn, request: Request, background: BackgroundTasks,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    report = get_report(db, report_id, user)
    try:
        manager_decide(db, report, user, body.decision == "approve", body.comment, request)
    except WorkflowError as exc:
        db.rollback()
        raise problems(422, exc.problems)
    db.commit()
    background.add_task(notifications.process_outbox)
    return {"ok": True, "status": report.status}


@router.post("/reports/{report_id}/ap")
def ap_action(report_id: int, body: DecisionIn, request: Request, background: BackgroundTasks,
              user: User = Depends(current_user), db: Session = Depends(get_db)):
    report = get_report(db, report_id, user)
    try:
        ap_decide(db, report, user, body.decision == "approve", body.comment, body.narration, request)
    except WorkflowError as exc:
        db.rollback()
        raise problems(422, exc.problems)
    except Exception as exc:  # export configuration error
        db.rollback()
        raise problems(422, f"Export failed: {exc}")
    db.commit()
    background.add_task(notifications.process_outbox)
    background.add_task(risk_retrain_if_due)
    return {"ok": True, "status": report.status}


def risk_retrain_if_due() -> None:
    db = SessionLocal()
    try:
        risk.train_risk_model(db)
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
    finally:
        db.close()


# ------------------------------------------------------------------ attachments

@router.get("/files/{attachment_id}")
def get_file(attachment_id: int, request: Request, user: User = Depends(current_user),
             db: Session = Depends(get_db)):
    att = db.get(Attachment, attachment_id)
    line = db.scalar(select(LineItem).where(or_(LineItem.attachment_id == attachment_id,
                                                LineItem.exception_attachment_id == attachment_id)).limit(1))
    if att is None:
        raise HTTPException(404, "File not found.")
    if line is None:
        # a receipt uploaded but not yet saved on a line: only the uploader may open it
        if att.uploaded_by_id != user.id:
            raise HTTPException(404, "File not found.")
    elif not can_view_attachments(line.report, user):
        raise HTTPException(404, "File not found.")
    if att.purged:
        raise HTTPException(404, "File purged under the retention policy.")
    path = attachment_path(att)
    if not path.exists():
        raise HTTPException(404, "File not found.")
    audit.log(db, "attachment_viewed", user_id=user.id, report_id=line.report_id if line else None,
              request=request, detail=f"{att.kind} '{att.original_name}'")
    db.commit()
    disposition = "inline" if att.content_type in ("application/pdf", "image/jpeg", "image/png") else "attachment"
    return FileResponse(path, media_type=att.content_type, filename=att.original_name,
                        content_disposition_type=disposition)


# exported for other routers
__all__ = ["router", "get_report", "can_view", "base_currency", "PENDING_AP"]
