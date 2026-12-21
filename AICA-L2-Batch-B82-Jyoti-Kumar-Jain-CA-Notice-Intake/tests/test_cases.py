import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.accounts.models import Substitute, VisibilityGrant
from apps.audit.models import AuditLog
from apps.cases.models import Case
from apps.cases.visibility import can_see_case, visible_cases
from apps.masters.models import ProceedingType
from apps.tasks.visibility import visible_tasks

from .conftest import d

pytestmark = pytest.mark.django_db


def test_case_ids_run_per_prefix_from_101(case_factory, base, people):
    c1, c2 = case_factory(), case_factory(ay="2022-23")
    assert (c1.case_code, c2.case_code) == ("148IT 101", "148IT 102")
    pt = ProceedingType.objects.create(code="SCR", name="Scrutiny", case_prefix="143IT")
    c3 = Case.objects.create(assessee=base["a1"], proceeding_type=pt, assessment_year="2023-24",
                             accountable_partner=people["p1"])
    assert c3.case_code == "143IT 101"
    assert c1.group == base["g1"]  # derived from primary group


def test_period_and_ay_validation(base, people):
    c = Case(assessee=base["a1"], proceeding_type=base["pt"], accountable_partner=people["p1"])
    with pytest.raises(ValidationError):
        c.full_clean()
    c.assessment_year = "2023-25"
    with pytest.raises(ValidationError):
        c.full_clean()


def test_partner_all_groups_sees_open_cases(case_factory, people):
    c = case_factory()
    assert can_see_case(people["p2"], c)
    assert not can_see_case(people["p3"], c)  # no all-groups flag, no grants
    assert not can_see_case(people["j1"], c)


def test_group_and_assessee_grants(case_factory, base, people):
    c = case_factory()
    VisibilityGrant.objects.create(user=people["j1"], group=base["g1"])
    assert can_see_case(people["j1"], c)
    VisibilityGrant.objects.create(user=people["j2"], assessee=base["a1"])
    assert can_see_case(people["j2"], c)


def test_restricted_case_only_for_listed_users(case_factory, base, people):
    c = case_factory(restricted=True, partner=people["p1"])
    assert can_see_case(people["p1"], c)  # accountable partner
    assert not can_see_case(people["p2"], c)  # all-groups does not apply
    VisibilityGrant.objects.create(user=people["s1"], group=base["g1"])
    assert not can_see_case(people["s1"], c)  # group grant does not apply
    c.restricted_users.add(people["s1"])
    assert can_see_case(people["s1"], c)


def test_substitute_gets_principal_visibility_in_date_range(case_factory, people):
    c = case_factory(restricted=True, partner=people["p1"])
    Substitute.objects.create(principal=people["p1"], substitute=people["p3"], from_date=d(-1), to_date=d(1))
    assert can_see_case(people["p3"], c)
    Substitute.objects.all().delete()
    Substitute.objects.create(principal=people["p1"], substitute=people["p3"], from_date=d(2), to_date=d(5))
    assert not can_see_case(people["p3"], c)


def test_participant_sees_own_task_not_other_tasks(task_factory, case_factory, people):
    c = case_factory()
    mine = task_factory(case=c, title="mine", executor=people["j1"])
    other = task_factory(case=c, title="other", task_type=None)
    other.title = "other"
    tasks = set(visible_tasks(people["j1"]))
    assert mine in tasks and other not in tasks
    assert c in visible_cases(people["j1"])


def test_case_detail_forbidden_and_restricted_view_audited(login, case_factory, people):
    c = case_factory(restricted=True)
    assert login(people["p2"]).get(reverse("case_detail", args=[c.pk])).status_code == 403
    assert login(people["p1"]).get(reverse("case_detail", args=[c.pk])).status_code == 200
    assert AuditLog.objects.filter(action="VIEW_RESTRICTED", object_id=str(c.pk)).exists()


def test_create_case_and_notice_via_screens(login, base, people):
    c = login(people["p1"])
    r = c.post(reverse("case_new"), {"assessee": base["a1"].pk, "proceeding_type": base["pt"].pk,
                                     "assessment_year": "2021-22", "accountable_partner": people["p1"].pk,
                                     "status": "OPEN"})
    assert r.status_code == 302, r.content
    case = Case.objects.get(assessment_year="2021-22")
    r = c.post(reverse("notice_new", args=[case.pk]), {
        "act": "IT1961", "section": base["sec"].pk, "din": "SYN/DIN/1", "notice_date": "01-12-2026",
        "receipt_date": "02-12-2026", "stated_deadline": "28-12-2026", "demand_amount": "1234567.50",
        "create_tasks": "on"})
    assert r.status_code == 302, r.content
    n = case.notices.get()
    assert str(n.stated_deadline) == "2026-12-28"
    t = n.tasks.get()
    assert t.title == "File reply" and t.executor is None  # waits for partner allotment
    # revised notice is a NEW notice linked to the earlier one
    r = c.post(reverse("notice_new", args=[case.pk]), {
        "act": "IT1961", "section": base["sec"].pk, "din": "SYN/DIN/2", "notice_date": "05-12-2026",
        "earlier_notice": n.pk, "relation": "REVISES"})
    assert r.status_code == 302
    assert case.notices.count() == 2 and n.links_in.get().relation == "REVISES"


def test_only_accountable_partner_sets_restricted(login, case_factory, people):
    c = case_factory(partner=people["p1"])
    r = login(people["p2"]).get(reverse("case_edit", args=[c.pk]))
    assert r.context["form"].fields["is_restricted"].disabled
