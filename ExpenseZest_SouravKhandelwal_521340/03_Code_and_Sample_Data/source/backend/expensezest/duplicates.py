"""Duplicate detection (Section 6)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .models import ACTIVE_STATUSES, Attachment, LineItem, Report


def normalize_invoice(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


@dataclass
class DuplicateResult:
    blocks: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _scope(report_id: int):
    """Lines in submitted, non-declined reports, or in the same report."""
    return or_(Report.status.in_(ACTIVE_STATUSES), Report.id == report_id)


def check_line(db: Session, report: Report, line: LineItem) -> DuplicateResult:
    res = DuplicateResult()
    if line.invoice_norm and line.expense_type_id:
        stmt = (select(LineItem, Report).join(Report, LineItem.report_id == Report.id)
                .where(LineItem.id != line.id,
                       LineItem.invoice_norm == line.invoice_norm,
                       LineItem.expense_type_id == line.expense_type_id,
                       _scope(report.id)))
        for other, rep in db.execute(stmt).all():
            where = "this report" if rep.id == report.id else rep.code
            res.blocks.append(f"Invoice {line.invoice_number} for this expense type is already claimed in {where}.")
    if line.attachment is not None:
        stmt = (select(LineItem, Report).join(Report, LineItem.report_id == Report.id)
                .join(Attachment, LineItem.attachment_id == Attachment.id)
                .where(LineItem.id != line.id,
                       Attachment.sha256 == line.attachment.sha256,
                       _scope(report.id)))
        for other, rep in db.execute(stmt).all():
            where = "this report" if rep.id == report.id else rep.code
            res.blocks.append(f"The same receipt file is already used in {where}.")
    if line.expense_type_id and line.expense_date and line.amount_base is not None:
        stmt = (select(LineItem, Report).join(Report, LineItem.report_id == Report.id)
                .where(LineItem.id != line.id,
                       Report.employee_id == report.employee_id,
                       LineItem.expense_type_id == line.expense_type_id,
                       LineItem.expense_date == line.expense_date,
                       LineItem.amount_base == line.amount_base,
                       _scope(report.id)))
        for other, rep in db.execute(stmt).all():
            where = "this report" if rep.id == report.id else rep.code
            res.warnings.append(
                f"Possible duplicate: same type, date and amount as a line in {where}.")
    return res


def check_report(db: Session, report: Report) -> dict[int, DuplicateResult]:
    return {line.id: check_line(db, report, line) for line in report.lines}
