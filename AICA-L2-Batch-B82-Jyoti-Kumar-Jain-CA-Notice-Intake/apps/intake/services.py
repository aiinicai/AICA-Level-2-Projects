"""Verification Inbox decisions. Nothing is filed or assigned until a verifier approves."""
import datetime as dt
import os

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import audit_event
from apps.cases.models import Case, Notice, NoticeLink
from apps.cases.visibility import visible_cases, visible_notices
from apps.core.permissions import require_cap
from apps.masters.models import Section
from apps.tasks.services import create_tasks_from_templates
from apps.vault.services import file_document, file_name_for

from . import pipeline
from .models import Proposal, Receipt

SOURCE_TO_NOTICE = {"FOLDER": Notice.FOLDER, "MANUAL": Notice.MANUAL, "MAIL": Notice.MAIL}


def _jsonable(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    if hasattr(v, "pk"):
        return str(v)
    if v is None or isinstance(v, (str, int, bool)):
        return v
    return str(v)


def _lock(proposal):
    p = Proposal.objects.select_for_update().get(pk=proposal.pk)
    if p.status not in Proposal.OPEN:
        raise ValidationError(f"This item was already {p.get_status_display().lower()}.")
    return p


def corrections(p):
    """Fields where the verifier changed what the rules extracted."""
    out = {}
    for key, human in (p.human_values or {}).items():
        machine = p.value(key)
        if machine is not None and str(machine) != str(human or ""):
            out[key] = [machine, human]
    return out


def approve(user, proposal, data, assessee):
    require_cap(user, "verify_notices")
    vault_file = None
    try:
        with transaction.atomic():
            p = _lock(proposal)
            receipt = p.document.receipts.order_by("received_at").first()
            case = _case(user, data, assessee)
            section, section_note = _section(data)
            version = file_document(p.document, case, data["category"],
                                    file_name_for(data.get("notice_date"), data["document_type"].name
                                                  if data.get("document_type") else "Notice",
                                                  data.get("section"), data.get("din"), p.document.ext or ".pdf"),
                                    user, data.get("document_type"))
            vault_file = version
            desc = "\n".join(x for x in [data.get("description") or "", section_note] if x)
            notice = Notice(case=case, act=data["act"], section=section, din=data.get("din") or "",
                            notice_date=data.get("notice_date"), service_date=data.get("service_date"),
                            receipt_date=data.get("receipt_date") or timezone.localdate(receipt.received_at),
                            stated_deadline=data.get("stated_deadline"), hearing_at=data.get("hearing_at"),
                            authority=data.get("authority"), demand_amount=data.get("demand_amount"),
                            penalty_amount=data.get("penalty_amount"), description=desc,
                            source=SOURCE_TO_NOTICE.get(receipt.source.kind, Notice.MANUAL),
                            document=version, created_by=user)
            notice.full_clean(exclude=["case", "document", "created_by", "source"])
            notice.save()
            earlier = data.get("earlier_notice")
            if earlier:
                prev = visible_notices(user).filter(pk=earlier).first()
                if not prev:
                    raise ValidationError("The earlier notice is not visible to you.")
                NoticeLink.objects.get_or_create(from_notice=notice, to_notice=prev,
                                                 defaults={"relation": data["relation"]})
            tasks = create_tasks_from_templates(user, notice) if data.get("create_tasks") else []
            _save_questions(user, notice, data.get("questions"), tasks)
            p.human_values = {k: _jsonable(v) for k, v in data.items()}
            p.status, p.notice, p.decided_by, p.decided_at = Proposal.APPROVED, notice, user, timezone.now()
            p.save()
            audit_event("NOTICE_APPROVED", p, user=user, diff={"notice": notice.pk, "case": case.pk,
                                                               "filed_as": version.rel_path,
                                                               "corrected": corrections(p), "tasks": len(tasks)})
            return notice, tasks
    except Exception:
        if vault_file is not None:  # roll back our own vault copy; the original is untouched
            from apps.vault.services import vault_abs
            try:
                os.remove(vault_abs(vault_file))
            except OSError:
                pass
        raise


def _save_questions(user, notice, text, tasks):
    from apps.cases.models import NoticeQuestion

    from .forms import parse_questions
    compliance = [t for t in tasks if t.task_type.is_compliance]
    task = compliance[0] if len(compliance) == 1 else None
    for i, q in enumerate(parse_questions(text)):
        NoticeQuestion.objects.create(notice=notice, number=q["number"], text=q["text"], order=i, task=task,
                                      updated_by=user)


def _case(user, data, assessee):
    if data.get("case"):
        case = visible_cases(user).filter(pk=data["case"], status=Case.OPEN).first()
        if not case:
            raise PermissionDenied("That case is not open or not visible to you.")
        if case.assessee_id != assessee.pk:
            raise ValidationError("The chosen case belongs to a different assessee.")
        return case
    require_cap(user, "manage_cases")
    case = Case(assessee=assessee, proceeding_type=data["proceeding_type"],
                assessment_year=data.get("assessment_year") or "", tax_year=data.get("tax_year") or "",
                block_period=data.get("block_period") or "", search_date=data.get("search_date"),
                authority=data.get("authority"), accountable_partner=data["accountable_partner"], created_by=user)
    case.full_clean(exclude=["case_code", "created_by"])
    case.save()
    return case


def _section(data):
    number = (data.get("section") or "").strip()
    if not number:
        return None, ""
    s = Section.objects.filter(act=data["act"], number__iexact=number, is_active=True).first()
    if not s:
        from .match import base_section
        s = Section.objects.filter(act=data["act"], number__iexact=base_section(number), is_active=True).first()
    if s:
        return s, ("" if s.number.upper() == number.upper() else f"Section as printed: {number}")
    return None, f"Section as printed: {number} (not in the Section master)"


def _decide(user, proposal, status, reason="", **extra):
    require_cap(user, "verify_notices")
    with transaction.atomic():
        p = _lock(proposal)
        p.status, p.reason, p.decided_by, p.decided_at = status, reason, user, timezone.now()
        for k, v in extra.items():
            setattr(p, k, v)
        p.save()
        audit_event(f"PROPOSAL_{status}", p, user=user, reason=reason)
    return p


def reject(user, proposal, reason):
    if not reason:
        raise ValidationError("Give a reason for rejecting.")
    return _decide(user, proposal, Proposal.REJECTED, reason)


def reclassify(user, proposal, reason):
    """Not a notice after all: its text and previews are deleted."""
    if not reason:
        raise ValidationError("Say what the file is instead.")
    p = _decide(user, proposal, Proposal.RECLASSIFIED, reason)
    pipeline.purge_content(p.document)
    Receipt.objects.filter(document=p.document).update(gate_result=Receipt.NOT_A_NOTICE)
    return p


def defer(user, proposal, until, reason=""):
    if not until or until <= timezone.localdate():
        raise ValidationError("Choose a date after today.")
    return _decide(user, proposal, Proposal.DEFERRED, reason, defer_until=until)


def unclassify(user, proposal, reason=""):
    require_cap(user, "verify_notices")
    with transaction.atomic():
        p = _lock(proposal)
        p.status, p.reason = Proposal.UNCLASSIFIED, reason
        p.save(update_fields=["status", "reason"])
        audit_event("PROPOSAL_UNCLASSIFIED", p, user=user, reason=reason)
    return p


def reopen_deferred(user, proposal):
    require_cap(user, "verify_notices")
    with transaction.atomic():
        p = _lock(proposal)
        p.status, p.defer_until = (Proposal.PENDING if p.suggested_assessee_id else Proposal.UNCLASSIFIED), None
        p.save(update_fields=["status", "defer_until"])
    return p


def rematch(user, proposal, assessee):
    """After a verifier picked or added the assessee, refresh the case / folder / related suggestions."""
    from . import match

    require_cap(user, "verify_notices")
    with transaction.atomic():
        p = _lock(proposal)
        fields = p.rule_extraction or {}
        section = (fields.get("section") or {}).get("value")
        proceeding = match.find_proceeding(section)
        case = match.find_case(assessee, proceeding, fields)
        if case and not proceeding:
            proceeding = case.proceeding_type
        p.suggested_assessee, p.suggested_case, p.suggested_proceeding = assessee, case, proceeding
        p.related_notices = match.related_notices(assessee, fields)
        p.suggested_folder = match.suggested_folder_path(assessee, match.period_label(fields),
                                                         proceeding.code if proceeding else "Proceeding")
        p.warnings = [w for w in p.warnings if "not in the assessee master" not in w]
        if p.status == Proposal.UNCLASSIFIED:
            p.status = Proposal.PENDING
        p.save()
        audit_event("PROPOSAL_ASSESSEE_SET", p, user=user, diff={"assessee": assessee.pk})
    return p
