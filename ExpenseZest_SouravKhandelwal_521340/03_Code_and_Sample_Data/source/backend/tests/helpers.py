import hashlib
import json
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select

from expensezest.duplicates import normalize_invoice
from expensezest.models import Attachment, ExpenseType, LineItem, Report, User


def user(db, username) -> User:
    return db.scalar(select(User).where(User.username == username))


def new_report(db, username, title="Test report") -> Report:
    u = user(db, username)
    r = Report(employee_id=u.id, employee=u, branch_id=u.branch_id, title=title, created_at=datetime.now())
    db.add(r)
    db.flush()
    return r


def fake_attachment(db, uid, kind="receipt", content=None) -> Attachment:
    data = content or uuid.uuid4().bytes
    att = Attachment(stored_name=f"test/{uuid.uuid4().hex}.pdf", original_name="r.pdf",
                     content_type="application/pdf", size=len(data),
                     sha256=hashlib.sha256(data).hexdigest(), kind=kind, uploaded_by_id=uid)
    db.add(att)
    db.flush()
    return att


def add_line(db, report, type_name, d, amount, inv=None, extra=None, approval=False, receipt=True,
             content=None) -> LineItem:
    et = db.scalar(select(ExpenseType).where(ExpenseType.name == type_name))
    inv = inv or uuid.uuid4().hex[:8]
    line = LineItem(report_id=report.id, expense_type_id=et.id, expense_type=et, expense_date=d,
                    invoice_number=inv, invoice_norm=normalize_invoice(inv), invoice_date=d,
                    currency="INR", amount=Decimal(amount), amount_base=Decimal(amount), purpose="Test purpose",
                    extra_json=json.dumps(extra or {}), created_at=datetime.now())
    if receipt:
        att = fake_attachment(db, report.employee_id, content=content)
        line.attachment_id, line.attachment = att.id, att
    if approval:
        att = fake_attachment(db, report.employee_id, kind="approval")
        line.exception_attachment_id, line.exception_attachment = att.id, att
    db.add(line)
    report.lines.append(line)
    db.flush()
    return line


D = date
