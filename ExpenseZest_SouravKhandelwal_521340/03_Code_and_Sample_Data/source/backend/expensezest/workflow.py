"""Report workflow: submit, manager decision, AP decision, export."""
from __future__ import annotations

from datetime import datetime

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import audit, notifications
from .duplicates import check_report
from .models import (
    APPROVED, DECLINED_AP, DECLINED_MANAGER, EDITABLE_STATUSES, EXPORTED, PENDING_AP,
    PENDING_MANAGER, ExportBatch, Report, ReportComment, User,
)
from .policy import EXCEPTION, apply_results, evaluate_report
from .settings_store import get_setting
from .tally_export import create_export, default_narration


class WorkflowError(Exception):
    def __init__(self, problems: list[str] | str):
        self.problems = [problems] if isinstance(problems, str) else problems
        super().__init__("; ".join(self.problems))


def ap_users(db: Session) -> list[User]:
    return [u for u in db.scalars(select(User).where(User.is_active.is_(True))) if u.has_role("ap")]


def reevaluate(db: Session, report: Report):
    results = evaluate_report(db, report)
    apply_results(report, results)
    dups = check_report(db, report)
    return results, dups


def line_label(report: Report, line) -> str:
    idx = next((i for i, li in enumerate(report.lines, 1) if li.id == line.id), 0)
    return f"Line {idx} ({line.expense_type.name if line.expense_type else 'no type'})"


def submission_problems(db: Session, report: Report) -> list[str]:
    problems: list[str] = []
    emp = report.employee
    if report.status not in EDITABLE_STATUSES:
        return [f"A report in status '{report.status}' cannot be submitted."]
    if not report.lines:
        problems.append("Add at least one line item.")
    if emp.manager_id is None:
        problems.append("No Manager is assigned to you. Please contact the Admin.")
    elif emp.is_self_managed and not emp.is_director:
        problems.append("Self-management is allowed only for Directors. Please contact the Admin.")
    results, dups = reevaluate(db, report)
    for line in report.lines:
        res = results.get(line.id)
        label = line_label(report, line)
        if res and res.missing:
            problems.append(f"{label}: missing {', '.join(res.missing)}.")
        if res and res.status == EXCEPTION and not line.exception_attachment_id:
            problems.append(f"{label}: policy exception requires the Manager approval email to be attached.")
        for b in dups[line.id].blocks:
            problems.append(f"{label}: {b}")
    return problems


def _comment(db: Session, report: Report, user: User, stage: str, decision: str, text: str) -> None:
    db.add(ReportComment(report_id=report.id, user_id=user.id, stage=stage, decision=decision,
                         text=text, at=datetime.now()))


def submit(db: Session, report: Report, user: User, request: Request | None = None) -> None:
    if report.employee_id != user.id:
        raise WorkflowError("Only the employee can submit this report.")
    problems = submission_problems(db, report)
    if problems:
        raise WorkflowError(problems)
    emp = report.employee
    now = datetime.now()
    previous = report.status
    report.submission_count += 1
    report.submitted_at = now
    report.updated_at = now
    report.branch_id = emp.branch_id
    if emp.is_self_managed and emp.is_director:
        report.status = PENDING_AP
        report.manager_decided_at = now
        audit.log(db, "submitted", user_id=user.id, report_id=report.id, request=request,
                  detail=f"{previous} -> {PENDING_MANAGER} (submission {report.submission_count})")
        audit.log(db, "status_change", user_id=user.id, report_id=report.id, request=request,
                  detail=f"Self-approved (Director): {PENDING_MANAGER} -> {PENDING_AP}")
        _comment(db, report, user, "Manager", "Self-approved (Director)", "")
        notifications.notify_ap(db, report, ap_users(db), "Manager step skipped: Self-approved (Director).")
    else:
        report.status = PENDING_MANAGER
        audit.log(db, "submitted", user_id=user.id, report_id=report.id, request=request,
                  detail=f"{previous} -> {PENDING_MANAGER} (submission {report.submission_count})")
        notifications.notify_submitted(db, report, emp.manager)


def can_manager_review(report: Report, user: User) -> bool:
    return (report.status == PENDING_MANAGER and report.employee.manager_id == user.id
            and report.employee_id != user.id)


def manager_decide(db: Session, report: Report, user: User, approve: bool, comment: str,
                   request: Request | None = None) -> None:
    if not can_manager_review(report, user):
        raise WorkflowError("You cannot review this report at its current stage.")
    comment = (comment or "").strip()
    now = datetime.now()
    report.manager_decided_at = now
    report.updated_at = now
    if approve:
        report.status = PENDING_AP
        _comment(db, report, user, "Manager", "Approved", comment)
        audit.log(db, "manager_approved", user_id=user.id, report_id=report.id, request=request,
                  detail=f"{PENDING_MANAGER} -> {PENDING_AP}. Comment: {comment}")
        notifications.notify_ap(db, report, ap_users(db), f"Approved by {user.full_name}.")
    else:
        if not comment:
            raise WorkflowError("A comment is mandatory when declining.")
        report.status = DECLINED_MANAGER
        _comment(db, report, user, "Manager", "Declined", comment)
        audit.log(db, "manager_declined", user_id=user.id, report_id=report.id, request=request,
                  detail=f"{PENDING_MANAGER} -> {DECLINED_MANAGER}. Comment: {comment}")
        notifications.notify_declined(db, report, user, "Manager", comment)


def can_ap_review(db: Session, report: Report, user: User) -> bool:
    if report.status != PENDING_AP or not user.has_role("ap"):
        return False
    if report.employee_id == user.id and get_setting(db, "workflow.ap_self_approval") != "1":
        return False
    return True


def ap_decide(db: Session, report: Report, user: User, approve: bool, comment: str,
              narration: str = "", request: Request | None = None) -> ExportBatch | None:
    if not can_ap_review(db, report, user):
        raise WorkflowError("You cannot review this report at its current stage "
                            "(AP users cannot approve their own reports).")
    comment = (comment or "").strip()
    now = datetime.now()
    report.updated_at = now
    if approve:
        dups = check_report(db, report)
        blocks = [f"{line_label(report, li)}: {b}" for li in report.lines for b in dups[li.id].blocks]
        if blocks:
            raise WorkflowError(blocks)
        report.status = APPROVED
        report.ap_approved_at = now
        report.ap_approved_by_id = user.id
        report.narration = (narration or "").strip() or default_narration(db, report)
        _comment(db, report, user, "AP", "Approved", comment)
        audit.log(db, "ap_approved", user_id=user.id, report_id=report.id, request=request,
                  detail=f"{PENDING_AP} -> {APPROVED}. Comment: {comment}")
        batch = create_export(db, report, user.id)
        audit.log(db, "export_created", user_id=user.id, report_id=report.id, request=request,
                  detail=f"Batch {batch.batch_code}: {', '.join(f['name'] for f in batch.files)}")
        notifications.notify_approved(db, report)
        return batch
    if not comment:
        raise WorkflowError("A comment is mandatory when declining.")
    report.status = DECLINED_AP
    _comment(db, report, user, "AP", "Declined", comment)
    audit.log(db, "ap_declined", user_id=user.id, report_id=report.id, request=request,
              detail=f"{PENDING_AP} -> {DECLINED_AP}. Comment: {comment}")
    notifications.notify_declined(db, report, user, "AP", comment)
    return None


def mark_downloaded(db: Session, batch: ExportBatch, user: User, filename: str,
                    request: Request | None = None) -> None:
    report = batch.report
    audit.log(db, "export_downloaded", user_id=user.id, report_id=report.id, request=request,
              detail=f"Batch {batch.batch_code}: {filename}")
    if batch.downloaded_at is None:
        batch.downloaded_at = datetime.now()
    has_xml = any(f["name"].endswith(".xml") for f in batch.files)
    if report.status == APPROVED and (filename.endswith(".xml") or not has_xml):
        report.status = EXPORTED
        report.exported_at = datetime.now()
        audit.log(db, "status_change", user_id=user.id, report_id=report.id, request=request,
                  detail=f"{APPROVED} -> {EXPORTED}")
        notifications.notify_exported(db, report, ap_users(db))


def reexport(db: Session, report: Report, user: User, reason: str,
             request: Request | None = None) -> ExportBatch:
    if report.status not in (APPROVED, EXPORTED):
        raise WorkflowError("Only approved or exported reports can be re-exported.")
    if not user.has_role("ap"):
        raise WorkflowError("Only AP can re-export.")
    reason = (reason or "").strip()
    if not reason:
        raise WorkflowError("A reason is mandatory for re-export.")
    batch = create_export(db, report, user.id, reexport=True, reason=reason)
    audit.log(db, "re_export", user_id=user.id, report_id=report.id, request=request,
              detail=f"Batch {batch.batch_code}. Reason: {reason}")
    return batch
