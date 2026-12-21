import datetime as dt

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.cases.models import Notice
from apps.core.middleware import acting_as
from apps.masters.models import Holiday, WorkflowTransition
from apps.tasks import services
from apps.tasks.models import Task, TaskEvidence

from .conftest import d

pytestmark = pytest.mark.django_db


def tr(task, to_code):
    return WorkflowTransition.objects.get(from_state=task.state, to_state__code=to_code).pk


def move(user, task, to_code, reason=""):
    with acting_as(user):
        return services.apply_transition(user, task, tr(task, to_code), reason)


def add_ack(task, user):
    return TaskEvidence.objects.create(task=task, kind="ACK", original_name="ack.pdf", stored_path="x", sha256="0" * 64,
                                       size_bytes=1, uploaded_by=user)


def test_junior_cannot_approve_and_partner_can(task_factory, people):
    t = task_factory(state_code="PARTNER_REVIEW", executor=people["j1"])
    with pytest.raises(PermissionDenied):
        move(people["j1"], t, "APPROVED")
    t = move(people["p1"], t, "APPROVED")
    assert t.state.code == "APPROVED"


def test_junior_moves_own_task_only(task_factory, people):
    t = task_factory(state_code="UNDER_PREPARATION", executor=people["j1"])
    assert move(people["j1"], t, "DRAFT_PREPARED").state.code == "DRAFT_PREPARED"
    t2 = task_factory(state_code="UNDER_PREPARATION", executor=people["j1"], title="x")
    with pytest.raises(PermissionDenied):
        move(people["j2"], t2, "DRAFT_PREPARED")  # j2 cannot even see it


def test_reason_required_for_rejection(task_factory, people):
    t = task_factory(state_code="SENIOR_REVIEW")
    with pytest.raises(ValidationError):
        move(people["p1"], t, "UNDER_PREPARATION")
    assert move(people["p1"], t, "UNDER_PREPARATION", "Fix schedule").state.code == "UNDER_PREPARATION"


def test_compliance_task_cannot_close_without_ack(task_factory, people):
    t = task_factory(state_code="SUBMITTED")
    with pytest.raises(ValidationError):
        move(people["p1"], t, "ACK_UPLOADED")
    # even via a configured transition straight to Closed
    t2 = task_factory(state_code="PENDING_DEPARTMENT", title="t2")
    with pytest.raises(ValidationError):
        move(people["p1"], t2, "CLOSED")
    add_ack(t, people["p1"])
    t = move(people["p1"], t, "ACK_UPLOADED")
    t = move(people["p1"], t, "CLOSED")
    assert t.is_closed and t.closure_kind == Task.ACK and t.closed_at


def test_draft_prepared_cannot_close_except_partner_authorised(task_factory, people):
    t = task_factory(state_code="DRAFT_PREPARED")
    assert not any(x.to_state.is_terminal for x in services.available_transitions(people["p1"], t))
    with pytest.raises(PermissionDenied):
        services.partner_close(people["s1"], t, "Senior trying to close")
    with pytest.raises(ValidationError):
        services.partner_close(people["p1"], t, "short")
    with acting_as(people["p1"]):
        t = services.partner_close(people["p1"], t, "Proceeding dropped by department")
    assert t.is_closed and t.closure_kind == Task.PARTNER_AUTH
    assert AuditLog.objects.filter(action="PARTNER_CLOSE", object_id=str(t.pk)).exists()


def test_non_compliance_task_closes_normally(task_factory, base, people):
    t = task_factory(state_code="PENDING_DEPARTMENT", task_type=base["info"])
    assert move(people["p1"], t, "CLOSED").is_closed


def test_reopen_needs_partner_and_reason(task_factory, people):
    t = task_factory(state_code="ACK_UPLOADED")
    add_ack(t, people["p1"])
    t = move(people["p1"], t, "CLOSED")
    assert services.available_transitions(people["s1"], t) == []
    t = move(people["p1"], t, "UNDER_PREPARATION", "Department reopened")
    assert not t.is_closed and t.closed_at is None


def test_one_open_task_per_notice_and_type(task_factory, case_factory, people):
    c = case_factory()
    n = Notice.objects.create(case=c, din="N1")
    task_factory(case=c, notice=n)
    with pytest.raises(IntegrityError), transaction.atomic():
        task_factory(case=c, notice=n)


def test_templates_do_not_duplicate_and_buffer_avoids_holidays(case_factory, people, base):
    c = case_factory()
    deadline = dt.date(2026, 12, 31)  # Thursday; minus 3 days = Monday 28-12
    Holiday.objects.create(date=dt.date(2026, 12, 28), name="Synthetic holiday")
    n = Notice.objects.create(case=c, stated_deadline=deadline)
    with acting_as(people["p1"]):
        created = services.create_tasks_from_templates(people["p1"], n)
        again = services.create_tasks_from_templates(people["p1"], n)
    assert len(created) == 1 and again == []
    t = created[0]
    assert t.internal_deadline == dt.date(2026, 12, 26)  # 28 holiday, 27 Sunday -> 26
    assert t.statutory_deadline is None and t.working_deadline == deadline  # suggestion only, not confirmed


def test_adjournment_request_is_not_extension(task_factory, people):
    t = task_factory(statutory_deadline=d(3))
    with acting_as(people["j1"]):
        pass
    t.executor = people["j1"]
    t.save()
    with acting_as(people["j1"]):
        services.record_adjournment(people["j1"], t, requested_to=d(30))
    t.refresh_from_db()
    assert t.working_deadline == d(3)
    with pytest.raises(PermissionDenied):
        services.record_adjournment(people["j1"], t, approved_to=d(30))
    with acting_as(people["s1"]):
        services.record_adjournment(people["p1"], t, approved_to=d(20))
    t.refresh_from_db()
    assert t.working_deadline == d(20)


def test_limitation_confirmed_by_partner_only(task_factory, people):
    t = task_factory()
    with pytest.raises(PermissionDenied):
        services.confirm_limitation(people["s1"], t, d(10))
    with acting_as(people["p1"]):
        services.confirm_limitation(people["p1"], t, d(10), "Typed from notice")
    t.refresh_from_db()
    assert t.statutory_confirmed_by == people["p1"] and t.working_deadline == d(10)
    assert t.history.filter(field="statutory_deadline").exists()


def test_blocked_task_cannot_reach_draft(task_factory, people):
    blocker = task_factory(title="blocker")
    t = task_factory(state_code="UNDER_PREPARATION", blocked_by=blocker, title="blocked")
    with pytest.raises(ValidationError):
        move(people["p1"], t, "DRAFT_PREPARED")


def test_parent_cannot_close_with_open_subtask(task_factory, people):
    parent = task_factory(state_code="DRAFT_PREPARED")
    task_factory(case=parent.case, parent=parent, title="sub")
    with pytest.raises(ValidationError):
        services.partner_close(people["p1"], parent, "Closing parent with open subtask")


def test_allot_restricted_case_needs_access(task_factory, case_factory, people):
    c = case_factory(restricted=True)
    t = task_factory(case=c)
    with pytest.raises(ValidationError):
        services.allot(people["p1"], t, executor=people["j1"])
    c.restricted_users.add(people["j1"])
    with acting_as(people["p1"]):
        services.allot(people["p1"], t, executor=people["j1"])
    t.refresh_from_db()
    assert t.executor == people["j1"] and t.accountable_partner == people["p1"]


def test_every_change_is_in_history(task_factory, people):
    t = task_factory()
    with acting_as(people["p1"]):
        t.pending_info = "Bank statements"
        t.save()
    h = t.history.get(field="pending_info")
    assert h.new_value == "Bank statements" and h.user == people["p1"]


def test_evidence_upload_download_and_audit(login, task_factory, people):
    t = task_factory(executor=people["j1"])
    c = login(people["j1"])
    f = SimpleUploadedFile("Ack receipt.pdf", b"%PDF-1.4 synthetic", content_type="application/pdf")
    r = c.post(reverse("evidence_upload", args=[t.pk]), {"kind": "ACK", "file": f})
    assert r.status_code == 302
    ev = t.evidence.get()
    assert ev.sha256 and ".." not in ev.stored_path
    r = c.get(reverse("evidence_download", args=[ev.pk]))
    assert r.status_code == 200 and b"".join(r.streaming_content) == b"%PDF-1.4 synthetic"
    assert AuditLog.objects.filter(action="DOWNLOAD", object_id=str(ev.pk)).exists()
    assert login(people["j2"]).get(reverse("evidence_download", args=[ev.pk])).status_code == 403


def test_bad_upload_type_rejected(login, task_factory, people):
    t = task_factory(executor=people["j1"])
    c = login(people["j1"])
    c.post(reverse("evidence_upload", args=[t.pk]), {"kind": "OTHER", "file": SimpleUploadedFile("x.exe", b"MZ")})
    assert not t.evidence.exists()


def test_task_screens_render(login, task_factory, people):
    t = task_factory(executor=people["j1"])
    for user in ("p1", "s1", "j1"):
        c = login(people[user])
        if user == "s1":
            continue  # seniors without grants cannot see this case
        assert c.get(reverse("task_detail", args=[t.pk])).status_code == 200
    c = login(people["p1"])
    r = c.post(reverse("task_transition", args=[t.pk]), {"transition": tr(t, "VERIFICATION")})
    assert r.status_code == 302
    t.refresh_from_db()
    assert t.state.code == "VERIFICATION"


def test_templates_follow_notice_section(base, people, case_factory):
    from apps.cases.models import Notice
    from apps.core.middleware import acting_as
    from apps.masters.models import Section, TaskTemplate
    from apps.tasks.services import create_tasks_from_templates
    case = case_factory()
    with acting_as(people["p1"]):
        TaskTemplate.objects.all().delete()
        TaskTemplate.objects.create(proceeding_type=base["pt"], task_type=base["reply"], title="Reply to 142(1)",
                                    applies_to_sections="142(1)")
        TaskTemplate.objects.create(proceeding_type=base["pt"], task_type=base["reply"], title="Reply to SCN",
                                    applies_to_sections="144")
        s142 = Section.objects.create(act="IT1961", number="142(1)")
        n1 = Notice.objects.create(case=case, section=s142)
        n2 = Notice.objects.create(case=case, description="Section as printed: 133(6) (not in the Section master)")
        t1 = create_tasks_from_templates(people["p1"], n1)
        t2 = create_tasks_from_templates(people["p1"], n2)
    assert [t.title for t in t1] == ["Reply to 142(1)"]
    assert [t.title for t in t2] == ["Reply to notice u/s 133(6)"]      # no template matched: fallback task
