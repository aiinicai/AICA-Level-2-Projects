"""Task workflow rules (CLAUDE.md rules 7, 8, 10; SRS TASK-3/4/7)."""
import datetime as dt

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.services import audit_event
from apps.cases.visibility import user_has_case_access
from apps.core.permissions import has_cap, require_cap
from apps.masters.models import Holiday, TaskTemplate, TaskType, Workflow, WorkflowTransition

from .models import Task
from .visibility import can_see_task

GATE_STATE = "DRAFT_PREPARED"  # a blocked task cannot reach this or later main states


def _ensure_visible(user, task):
    if not can_see_task(user, task):
        raise PermissionDenied("You cannot see this task.")


def _is_participant(user, task):
    return bool(user.principals() & task.participants())


def can_act(user, task, transition):
    if user.role not in transition.roles():
        return False
    if transition.required_cap and not has_cap(user, transition.required_cap):
        return False
    if not has_cap(user, "change_status"):
        return False
    if user.role == "JUNIOR" and not _is_participant(user, task):
        return False
    return True


def available_transitions(user, task):
    if task.state.is_terminal and not has_cap(user, "reopen_tasks"):
        return []
    qs = WorkflowTransition.objects.filter(workflow=task.workflow, from_state=task.state).select_related("to_state")
    return [t for t in qs if can_act(user, task, t)]


def _open_subtasks(task):
    return task.subtasks.filter(is_closed=False).exists()


@transaction.atomic
def apply_transition(user, task, transition_id, reason=""):
    _ensure_visible(user, task)
    task = Task.objects.select_for_update().get(pk=task.pk)
    t = WorkflowTransition.objects.select_related("to_state", "from_state").filter(
        pk=transition_id, workflow=task.workflow).first()
    if not t or t.from_state_id != task.state_id:
        raise ValidationError("That step is not available from the current status.")
    if not can_act(user, task, t):
        raise PermissionDenied("You are not allowed to take this step.")
    reason = (reason or "").strip()
    if t.needs_reason and not reason:
        raise ValidationError("A reason is required for this step.")
    to = t.to_state
    if task.blocked_by_id and not task.blocked_by.is_closed and not to.is_side and to.order >= _gate_order(task):
        raise ValidationError(f"Blocked by '{task.blocked_by.title}', which is still open.")
    if to.code == "ACK_UPLOADED" and not task.has_ack():
        raise ValidationError("Upload the submission acknowledgement first.")
    if to.is_terminal:
        # Rule 8: a compliance task closes only with acknowledgement (partner closure is a separate action)
        if task.task_type.is_compliance and not task.has_ack():
            raise ValidationError("A compliance task needs an uploaded acknowledgement, or a partner-authorised closure.")
        if _open_subtasks(task):
            raise ValidationError("Close the subtasks first.")
        task.is_closed, task.closed_at, task.closure_kind = True, timezone.now(), Task.ACK
    elif task.state.is_terminal:  # reopening
        task.is_closed, task.closed_at, task.closure_kind, task.closure_reason = False, None, "", ""
    if to.code == "ADJ_GRANTED" and not task.adjournment_approved_to:
        raise ValidationError("Enter the approved adjournment date first (Deadlines panel).")
    before = task.state
    task.state = to
    task._history_note = reason
    try:
        with transaction.atomic():
            task.save()
    except IntegrityError:
        raise ValidationError("Another open task of this type already exists for this notice.")
    audit_event("TRANSITION", task, diff={"state": [before.label, to.label]}, reason=reason)
    return task


def _gate_order(task):
    st = task.workflow.states.filter(code=GATE_STATE).first()
    return st.order if st else 10**6


@transaction.atomic
def partner_close(user, task, reason):
    _ensure_visible(user, task)
    require_cap(user, "authorise_closure")
    reason = (reason or "").strip()
    if len(reason) < 10:
        raise ValidationError("Give a reason of at least 10 characters for partner-authorised closure.")
    task = Task.objects.select_for_update().get(pk=task.pk)
    if task.is_closed:
        raise ValidationError("Task is already closed.")
    if _open_subtasks(task):
        raise ValidationError("Close the subtasks first.")
    terminal = task.workflow.states.filter(is_terminal=True).order_by("order").first()
    before = task.state
    task.state = terminal
    task.is_closed, task.closed_at = True, timezone.now()
    task.closure_kind, task.closure_reason = Task.PARTNER_AUTH, reason
    task._history_note = f"Partner-authorised closure: {reason}"
    task.save()
    audit_event("PARTNER_CLOSE", task, diff={"state": [before.label, terminal.label]}, reason=reason)
    return task


def allot(user, task, **people):
    _ensure_visible(user, task)
    require_cap(user, "allot_tasks")
    for role, person in people.items():
        if person and not user_has_case_access(person, task.case):
            raise ValidationError(f"{person} has no access to this restricted case. Add them to the case first.")
        if person and not person.is_active:
            raise ValidationError(f"{person} is inactive.")
    for role, person in people.items():
        setattr(task, role, person)
    task._history_note = "Allotment"
    task.save()
    audit_event("ALLOT", task, diff={k: str(v or "") for k, v in people.items()})
    return task


def confirm_limitation(user, task, date, reason=""):
    _ensure_visible(user, task)
    require_cap(user, "confirm_limitation")
    if not date:
        raise ValidationError("Enter the limitation date.")
    task.statutory_deadline = date
    task.statutory_confirmed_by = user
    task.statutory_confirmed_at = timezone.now()
    task._history_note = reason or "Limitation confirmed by partner"
    task.save()
    audit_event("CONFIRM_LIMITATION", task, diff={"statutory_deadline": date.isoformat()}, reason=reason)
    return task


def record_adjournment(user, task, requested_to=None, approved_to=None, reason=""):
    _ensure_visible(user, task)
    if requested_to is not None:
        require_cap(user, "record_adjournment_request")
        if user.role == "JUNIOR" and not _is_participant(user, task):
            raise PermissionDenied
        task.adjournment_requested_to = requested_to
    if approved_to is not None:
        require_cap(user, "record_adjournment_approval")
        task.adjournment_approved_to = approved_to
    task._history_note = reason
    task.save()
    audit_event("ADJOURNMENT", task, diff={"requested_to": str(requested_to or ""), "approved_to": str(approved_to or "")},
                reason=reason)
    return task


def previous_working_day(d):
    holidays = set(Holiday.objects.filter(date__gte=d - dt.timedelta(days=30), date__lte=d).values_list("date", flat=True))
    while d.weekday() == 6 or d in holidays:
        d -= dt.timedelta(days=1)
    return d


def suggested_internal_deadline(deadline, buffer_days):
    """Suggestion only: deadline minus buffer, moved earlier off Sundays/holidays. Never extends anything."""
    if not deadline:
        return None
    return previous_working_day(deadline - dt.timedelta(days=buffer_days))


def default_state(workflow):
    return workflow.states.filter(is_side=False, is_terminal=False).order_by("order").first()


def workflow_for(case):
    return case.proceeding_type.workflow or Workflow.default()


def create_tasks_from_templates(user, notice):
    case = notice.case
    wf = workflow_for(case)
    created = []
    section = notice.section.number if notice.section_id else _printed_section(notice)
    for tpl in TaskTemplate.objects.filter(proceeding_type=case.proceeding_type, is_active=True).select_related("task_type"):
        if not tpl.applies_to(section):
            continue
        if Task.objects.filter(notice=notice, task_type=tpl.task_type, title=tpl.title, is_closed=False,
                               parent=None).exists():
            continue
        t = Task(case=case, notice=notice, task_type=tpl.task_type, title=tpl.title,
                 accountable_partner=case.accountable_partner, workflow=wf, state=default_state(wf),
                 statutory_deadline=None,
                 internal_deadline=suggested_internal_deadline(notice.stated_deadline, tpl.buffer_days),
                 created_by=user)
        t.save()
        created.append(t)
    if not created and not Task.objects.filter(notice=notice, parent=None).exists():
        created.append(_receipt_task(user, notice, wf))
    return created


def _printed_section(notice):
    """Section kept as printed when it is not in the Section master ('Section as printed: 142(1)')."""
    import re
    m = re.search(r"Section as printed:\s*([0-9A-Za-z()]+)", notice.description or "")
    return m.group(1) if m else ""


def _receipt_task(user, notice, wf):
    """No template for this proceeding: still open one task for the notice, waiting for allotment."""
    case = notice.case
    code = case.proceeding_type.code
    tt = (TaskType.objects.filter(is_active=True, name__istartswith=code + " ").first()
          or TaskType.objects.filter(is_active=True, name__iexact=code).first())
    if tt is None:
        tt, _ = TaskType.objects.get_or_create(name="Reply to notice", defaults={"is_compliance": True,
                                                                                "default_buffer_days": 3})
    printed = notice.section.number if notice.section_id else _printed_section(notice)
    sec = f" u/s {printed}" if printed else ""
    dated = f" dated {notice.notice_date:%d-%m-%Y}" if notice.notice_date else ""
    t = Task(case=case, notice=notice, task_type=tt, title=f"Reply to notice{sec}{dated}"[:200],
             accountable_partner=case.accountable_partner, workflow=wf, state=default_state(wf),
             internal_deadline=suggested_internal_deadline(notice.stated_deadline, tt.default_buffer_days),
             created_by=user)
    t.save()
    return t
