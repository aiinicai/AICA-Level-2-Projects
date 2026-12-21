import datetime as dt

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.core.middleware import acting_as
from apps.masters.models import Assessee, Group, ProceedingType, Section, TaskTemplate, TaskType, Workflow

PW = "Synthetic-Test-Pass-99"


@pytest.fixture(autouse=True)
def _evidence_root(settings, tmp_path):
    settings.CA_EVIDENCE_ROOT = tmp_path / "evidence"


def make_user(username, role="JUNIOR", **kw):
    u = User(username=username, first_name=username.title(), role=role, **kw)
    u.set_password(PW)
    u.save()
    return u


@pytest.fixture
def people(db):
    return {
        "p1": make_user("p1", "PARTNER", is_admin=True, all_groups_visibility=True),
        "p2": make_user("p2", "PARTNER", all_groups_visibility=True),
        "p3": make_user("p3", "PARTNER", all_groups_visibility=False),
        "s1": make_user("s1", "SENIOR"),
        "j1": make_user("j1", "JUNIOR"),
        "j2": make_user("j2", "JUNIOR"),
    }


@pytest.fixture
def base(db, people):
    with acting_as(people["p1"]):
        g1 = Group.objects.create(code="G1", name="Group One", accountable_partner=people["p1"])
        g2 = Group.objects.create(code="G2", name="Group Two", accountable_partner=people["p2"])
        a1 = Assessee.objects.create(pan="AAAPA1234A", name="Synthetic Person", status="INDIVIDUAL", primary_group=g1)
        a2 = Assessee.objects.create(pan="BBBFB1234B", name="Synthetic Firm", status="FIRM", primary_group=g2)
        pt = ProceedingType.objects.create(code="REASSESS", name="Reassessment", case_prefix="148IT", period_kind="AY")
        sec = Section.objects.create(act="IT1961", number="148")
        reply = TaskType.objects.create(name="Reply", is_compliance=True)
        info = TaskType.objects.create(name="Collect info", is_compliance=False, default_buffer_days=5)
        TaskTemplate.objects.create(proceeding_type=pt, task_type=reply, title="File reply", buffer_days=3)
    return dict(g1=g1, g2=g2, a1=a1, a2=a2, pt=pt, sec=sec, reply=reply, info=info, wf=Workflow.default())


@pytest.fixture
def case_factory(base, people):
    from apps.cases.models import Case

    def make(assessee=None, partner=None, restricted=False, ay="2023-24"):
        with acting_as(people["p1"]):
            c = Case(assessee=assessee or base["a1"], proceeding_type=base["pt"], assessment_year=ay,
                     accountable_partner=partner or people["p1"], is_restricted=restricted)
            c.full_clean()
            c.save()
        return c
    return make


@pytest.fixture
def task_factory(base, people, case_factory):
    from apps.tasks.models import Task
    from apps.tasks.services import default_state

    def make(case=None, task_type=None, notice=None, state_code=None, **kw):
        case = case or case_factory()
        wf = base["wf"]
        state = wf.states.get(code=state_code) if state_code else default_state(wf)
        with acting_as(people["p1"]):
            t = Task(case=case, task_type=task_type or base["reply"], notice=notice, title=kw.pop("title", "Task"),
                     accountable_partner=case.accountable_partner, workflow=wf, state=state, **kw)
            t.save()
        return t
    return make


@pytest.fixture
def login(client):
    def do(user):
        client.force_login(user)
        s = client.session
        s["ca_login_at"] = timezone.now().timestamp()
        s["ca_last_activity"] = timezone.now().timestamp()
        s.save()
        return client
    return do


def d(days):
    return timezone.localdate() + dt.timedelta(days=days)
