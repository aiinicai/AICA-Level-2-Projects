"""JSON shapes returned by the API."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from ..models import (
    APPROVED, DECLINED_AP, DECLINED_MANAGER, DRAFT, EXPORTED, PENDING_AP, PENDING_MANAGER,
    Attachment, LineItem, Report, User,
)

# Ribbon groups shown in the interface
STAGE = {
    DRAFT: "draft", PENDING_MANAGER: "in_process", PENDING_AP: "in_process",
    DECLINED_MANAGER: "rejected", DECLINED_AP: "rejected", APPROVED: "approved", EXPORTED: "approved",
}


def num(v) -> float | None:
    return float(v) if v is not None else None


def iso(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    return str(v)


def user_brief(u: User | None) -> dict | None:
    if u is None:
        return None
    return {"id": u.id, "username": u.username, "full_name": u.full_name}


def user_full(u: User) -> dict:
    return {
        **user_brief(u), "email": u.email, "roles": u.role_list, "branch_id": u.branch_id,
        "branch": u.branch.name if u.branch else None, "manager_id": u.manager_id,
        "manager": u.manager.full_name if u.manager and not u.is_self_managed else None,
        "is_self_managed": u.is_self_managed, "is_director": u.is_director, "is_short_term": u.is_short_term,
        "is_active": u.is_active, "must_change_password": u.must_change_password,
        "locked": bool(u.locked_until and u.locked_until > datetime.now()),
        "cost_centre": u.cost_centre, "party_ledger": u.party_ledger, "bill_ref_name": u.bill_ref_name,
        "last_login": iso(u.last_login),
    }


def attachment(a: Attachment | None) -> dict | None:
    if a is None:
        return None
    return {"id": a.id, "name": a.original_name, "size": a.size, "content_type": a.content_type,
            "purged": a.purged}


def line(li: LineItem, dup=None) -> dict:
    return {
        "id": li.id,
        "expense_type_id": li.expense_type_id,
        "expense_type": li.expense_type.name if li.expense_type else None,
        "expense_date": iso(li.expense_date), "invoice_number": li.invoice_number,
        "invoice_date": iso(li.invoice_date), "currency": li.currency, "amount": num(li.amount),
        "exchange_rate": num(li.exchange_rate), "amount_base": num(li.amount_base), "purpose": li.purpose,
        "extra": li.extra, "policy_status": li.policy_status, "policy": li.policy_detail,
        "excess_base": num(li.excess_base),
        "attachment": attachment(li.attachment), "exception_attachment": attachment(li.exception_attachment),
        "ai": {"predicted_type_id": li.predicted_type_id, "confidence": li.predicted_confidence},
        "duplicates": {"blocks": dup.blocks, "warnings": dup.warnings} if dup is not None else None,
    }


def report_summary(r: Report) -> dict:
    return {
        "id": r.id, "code": r.code, "title": r.title, "status": r.status, "stage": STAGE[r.status],
        "employee": user_brief(r.employee), "branch": r.branch.name if r.branch else None,
        "created_at": iso(r.created_at), "submitted_at": iso(r.submitted_at),
        "ap_approved_at": iso(r.ap_approved_at), "exported_at": iso(r.exported_at),
        "line_count": len(r.lines), "total": num(r.total_base),
        "exceptions": sum(1 for li in r.lines if li.policy_status == "Exception"),
        "submission_count": r.submission_count,
    }


def money(v: Decimal | None) -> float | None:
    return num(v)
