from datetime import date

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DatabaseError

from expensezest.models import (
    APPROVED, DECLINED_AP, DECLINED_MANAGER, EXPORTED, PENDING_AP, PENDING_MANAGER, AuditLog, OutboxEmail,
)
from expensezest.workflow import (
    WorkflowError, ap_decide, manager_decide, mark_downloaded, reexport, submit,
)

from .helpers import add_line, new_report, user


def test_submit_blocked_without_attachment(db):
    r = new_report(db, "t.emp")
    add_line(db, r, "Meals", date(2026, 8, 1), "500", receipt=False)
    with pytest.raises(WorkflowError) as e:
        submit(db, r, user(db, "t.emp"))
    assert any("Receipt attachment" in p for p in e.value.problems)


def test_exception_requires_approval_email(db):
    r = new_report(db, "t.emp")
    add_line(db, r, "Broadband installation", date(2026, 8, 1), "800")
    with pytest.raises(WorkflowError) as e:
        submit(db, r, user(db, "t.emp"))
    assert any("approval email" in p for p in e.value.problems)
    r2 = new_report(db, "t.emp")
    add_line(db, r2, "Broadband installation", date(2026, 8, 1), "800", approval=True)
    submit(db, r2, user(db, "t.emp"))
    assert r2.status == PENDING_MANAGER


def test_duplicate_invoice_blocks_across_employees(db):
    a = new_report(db, "t.emp")
    add_line(db, a, "Meals", date(2026, 8, 1), "500", inv="INV-1001")
    submit(db, a, user(db, "t.emp"))
    b = new_report(db, "t.blr")
    add_line(db, b, "Meals", date(2026, 8, 2), "700", inv="inv 1001")
    with pytest.raises(WorkflowError) as e:
        submit(db, b, user(db, "t.blr"))
    assert any("already claimed" in p for p in e.value.problems)


def test_duplicate_file_hash_blocks(db):
    a = new_report(db, "t.emp")
    add_line(db, a, "Meals", date(2026, 8, 1), "500", content=b"same-file")
    submit(db, a, user(db, "t.emp"))
    b = new_report(db, "t.emp")
    add_line(db, b, "Stationery", date(2026, 8, 3), "300", content=b"same-file")
    with pytest.raises(WorkflowError) as e:
        submit(db, b, user(db, "t.emp"))
    assert any("same receipt file" in p for p in e.value.problems)


def test_declined_lines_are_not_duplicates(db):
    a = new_report(db, "t.emp")
    add_line(db, a, "Meals", date(2026, 8, 1), "500", inv="INV-2002")
    submit(db, a, user(db, "t.emp"))
    manager_decide(db, a, user(db, "t.manager"), False, "Wrong report")
    b = new_report(db, "t.emp")
    add_line(db, b, "Meals", date(2026, 8, 1), "500", inv="INV-2002")
    submit(db, b, user(db, "t.emp"))
    assert b.status == PENDING_MANAGER


def test_director_skips_manager_step(db):
    r = new_report(db, "t.director")
    add_line(db, r, "Meals", date(2026, 8, 1), "900")
    submit(db, r, user(db, "t.director"))
    assert r.status == PENDING_AP
    db.flush()
    details = [a.detail for a in db.scalars(select(AuditLog).where(AuditLog.report_id == r.id))]
    assert any("Self-approved (Director)" in d for d in details)


def test_decline_requires_comment_and_full_cycle_repeats(db):
    emp, mgr, ap = user(db, "t.emp"), user(db, "t.manager"), user(db, "t.ap")
    r = new_report(db, "t.emp")
    add_line(db, r, "Meals", date(2026, 8, 1), "450")
    submit(db, r, emp)
    with pytest.raises(WorkflowError):
        manager_decide(db, r, mgr, False, "  ")
    manager_decide(db, r, mgr, True, "")
    assert r.status == PENDING_AP
    with pytest.raises(WorkflowError):
        ap_decide(db, r, ap, False, "")
    ap_decide(db, r, ap, False, "Manager missed the exception")
    assert r.status == DECLINED_AP
    submit(db, r, emp)
    assert r.status == PENDING_MANAGER and r.submission_count == 2
    manager_decide(db, r, mgr, True, "")
    batch = ap_decide(db, r, ap, True, "")
    assert r.status == APPROVED and batch is not None
    mark_downloaded(db, batch, ap, next(f["name"] for f in batch.files if f["kind"] == "xml"))
    assert r.status == EXPORTED
    db.flush()
    subjects = [o.subject for o in db.scalars(select(OutboxEmail).where(OutboxEmail.report_id == r.id))]
    assert any("declined" in s for s in subjects) and any("exported" in s for s in subjects)


def test_manager_cannot_review_other_teams(db):
    r = new_report(db, "t.emp")
    add_line(db, r, "Meals", date(2026, 8, 1), "450")
    submit(db, r, user(db, "t.emp"))
    with pytest.raises(WorkflowError):
        manager_decide(db, r, user(db, "t.ap"), True, "")


def test_ap_cannot_approve_own_report(db):
    r = new_report(db, "t.ap")
    add_line(db, r, "Meals", date(2026, 8, 1), "450")
    submit(db, r, user(db, "t.ap"))
    manager_decide(db, r, user(db, "t.director"), True, "")
    with pytest.raises(WorkflowError):
        ap_decide(db, r, user(db, "t.ap"), True, "")


def test_reexport_requires_reason_and_is_logged(db):
    r = new_report(db, "t.director")
    add_line(db, r, "Meals", date(2026, 8, 1), "650")
    submit(db, r, user(db, "t.director"))
    ap = user(db, "t.ap")
    ap_decide(db, r, ap, True, "")
    with pytest.raises(WorkflowError):
        reexport(db, r, ap, "")
    batch = reexport(db, r, ap, "Ledger renamed in Tally")
    assert batch.is_reexport
    db.flush()
    assert db.scalar(select(AuditLog).where(AuditLog.report_id == r.id, AuditLog.action == "re_export"))


def test_audit_log_is_append_only(db):
    db.execute(text("INSERT INTO audit_log (at, action, detail, ip) VALUES (CURRENT_TIMESTAMP, 'x', '', '')"))
    with pytest.raises(DatabaseError):
        db.execute(text("UPDATE audit_log SET detail = 'tampered'"))
    db.rollback()
    with pytest.raises(DatabaseError):
        db.execute(text("DELETE FROM audit_log"))
    db.rollback()
