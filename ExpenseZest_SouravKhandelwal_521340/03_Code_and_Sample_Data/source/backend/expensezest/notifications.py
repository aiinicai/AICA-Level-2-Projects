"""Email notifications through Microsoft Graph sendMail, with an outbox table.

Every notification is written to the outbox. When Graph credentials are configured, pending
items are sent through the shared mailbox; otherwise they are marked "logged" so the workflow
can be tested without Microsoft 365. Emails contain a link to the report and no attachments.
"""
from __future__ import annotations

import logging
from datetime import datetime
from html import escape

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .db import SessionLocal
from .models import OutboxEmail, Report, User

log = logging.getLogger("expense.mail")
_token_cache: dict = {}


def queue(db: Session, to: list[str], subject: str, body: str, report_id: int | None = None) -> None:
    recipients = sorted({t.strip() for t in to if t and t.strip()})
    if not recipients:
        return
    db.add(OutboxEmail(to_addr=";".join(recipients), subject=subject[:300], body=body,
                       report_id=report_id, status="pending"))


def report_link(report: Report) -> str:
    return f"{config.BASE_URL}/reports/{report.id}"


def _body(greeting: str, lines: list[str], report: Report) -> str:
    parts = [f"<p>{escape(greeting)}</p>"] + [f"<p>{escape(line)}</p>" for line in lines]
    parts.append(f'<p><a href="{report_link(report)}">Open report {report.code}</a></p>')
    parts.append("<p style='color:#A7A79C;font-size:12px'>ExpenseZest Expense Reimbursement. "
                 "This is an automated message.</p>")
    return "\n".join(parts)


def notify_submitted(db: Session, report: Report, manager: User) -> None:
    queue(db, [manager.email], f"Expense report {report.code} awaiting your approval",
          _body(f"Dear {manager.full_name},",
                [f"{report.employee.full_name} has submitted expense report {report.code} "
                 f"({report.title}) for your approval."], report), report.id)


def notify_ap(db: Session, report: Report, ap_users: list[User], reason: str) -> None:
    queue(db, [u.email for u in ap_users], f"Expense report {report.code} awaiting AP review",
          _body("Dear Accounts Payable team,",
                [f"Expense report {report.code} ({report.title}) from {report.employee.full_name} "
                 f"is ready for AP review. {reason}"], report), report.id)


def notify_declined(db: Session, report: Report, by: User, stage: str, comment: str) -> None:
    queue(db, [report.employee.email], f"Expense report {report.code} declined by {stage}",
          _body(f"Dear {report.employee.full_name},",
                [f"Your expense report {report.code} ({report.title}) was declined by "
                 f"{by.full_name} ({stage}).", f"Comment: {comment}",
                 "Please correct the report and resubmit it."], report), report.id)


def notify_approved(db: Session, report: Report) -> None:
    queue(db, [report.employee.email], f"Expense report {report.code} approved",
          _body(f"Dear {report.employee.full_name},",
                [f"Your expense report {report.code} ({report.title}) has been approved by "
                 "Accounts Payable and will be processed for payment."], report), report.id)


def notify_exported(db: Session, report: Report, ap_users: list[User]) -> None:
    queue(db, [report.employee.email] + [u.email for u in ap_users],
          f"Expense report {report.code} exported to Tally",
          _body("Dear colleague,",
                [f"Expense report {report.code} ({report.title}) has been exported for import "
                 "into Tally Prime."], report), report.id)


# ------------------------------------------------------------------ delivery

def _graph_token() -> str:
    import msal
    app = _token_cache.get("app")
    if app is None:
        app = msal.ConfidentialClientApplication(
            config.GRAPH_CLIENT_ID,
            authority=f"https://login.microsoftonline.com/{config.GRAPH_TENANT_ID}",
            client_credential=config.GRAPH_CLIENT_SECRET,
        )
        _token_cache["app"] = app
    result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
    if "access_token" not in result:
        raise RuntimeError(result.get("error_description") or "Could not obtain Graph token")
    return result["access_token"]


def _send_graph(item: OutboxEmail) -> None:
    token = _graph_token()
    payload = {
        "message": {
            "subject": item.subject,
            "body": {"contentType": "HTML", "content": item.body},
            "toRecipients": [{"emailAddress": {"address": a}} for a in item.to_addr.split(";") if a],
        },
        "saveToSentItems": True,
    }
    url = f"https://graph.microsoft.com/v1.0/users/{config.GRAPH_SENDER}/sendMail"
    resp = httpx.post(url, json=payload, headers={"Authorization": f"Bearer {token}"}, timeout=20)
    if resp.status_code >= 300:
        raise RuntimeError(f"Graph sendMail failed with HTTP {resp.status_code}: {resp.text[:300]}")


def process_outbox(limit: int = 50) -> None:
    """Deliver pending emails. Runs as a background task after each request that queues mail."""
    db = SessionLocal()
    try:
        items = db.scalars(select(OutboxEmail).where(OutboxEmail.status.in_(["pending"]))
                           .order_by(OutboxEmail.id).limit(limit)).all()
        for item in items:
            if not config.graph_configured():
                item.status = "logged"
                item.error = "Microsoft Graph is not configured; message recorded only."
                continue
            try:
                _send_graph(item)
                item.status = "sent"
                item.sent_at = datetime.now()
                item.error = ""
            except Exception as exc:  # noqa: BLE001 - record any delivery failure
                log.warning("Email %s failed: %s", item.id, exc)
                item.status = "failed"
                item.error = str(exc)[:1000]
        db.commit()
    finally:
        db.close()
