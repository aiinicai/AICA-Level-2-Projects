"""Load SYNTHETIC demo data (CLAUDE.md rule 13). Never run against the live database."""
import datetime as dt
import random
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Substitute, User
from apps.cases.models import Case, Notice
from apps.core.middleware import acting_as
from apps.masters.models import (Assessee, AssesseeEmail, Authority, DocumentType, Group, Holiday, Priority,
                                 ProceedingType, Section, TaskTemplate, TaskType, Workflow)
from apps.tasks.models import Task
from apps.tasks.services import create_tasks_from_templates

DEMO_PASSWORD = "Demo-Only-Pass-2026"

PEOPLE = [
    ("partner1", "Asha", "Partner", "PARTNER", True), ("partner2", "Bharat", "Partner", "PARTNER", False),
    ("partner3", "Chitra", "Partner", "PARTNER", False), ("partner4", "Dev", "Partner", "PARTNER", False),
    ("senior1", "Esha", "Senior", "SENIOR", False), ("senior2", "Farhan", "Senior", "SENIOR", False),
    ("junior1", "Gita", "Junior", "JUNIOR", False), ("junior2", "Hari", "Junior", "JUNIOR", False),
]


class Command(BaseCommand):
    help = "Load synthetic demo data. Refuses to run if cases already exist, unless --force."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true")

    @transaction.atomic
    def handle(self, force=False, **o):
        if Case.objects.exists() and not force:
            raise CommandError("Cases already exist. Demo data is for an empty database only.")
        rnd = random.Random(42)
        users = {}
        for username, first, last, role, admin in PEOPLE:
            u, created = User.objects.get_or_create(username=username, defaults=dict(
                first_name=first, last_name=f"({last}, demo)", role=role, is_admin=admin,
                all_groups_visibility=(role == "PARTNER"), is_verifier=(username == "senior1")))
            if created:
                u.set_password(DEMO_PASSWORD)
                u.save()
            users[username] = u
        with acting_as(users["partner1"]):
            self._seed(users, rnd)
        self.stdout.write(self.style.SUCCESS(f"Demo data loaded. All demo users have password {DEMO_PASSWORD}"))

    def _seed(self, users, rnd):
        partners = [users[f"partner{i}"] for i in range(1, 5)]
        groups = []
        for i, name in enumerate(["Sunrise Demo Group", "Riverbank Demo Group", "Hilltop Demo Group"]):
            g, _ = Group.objects.get_or_create(code=f"DEMO{i+1}", defaults={"name": name, "accountable_partner": partners[i]})
            groups.append(g)
        p1961 = []
        for num in ["142(1)", "143(2)", "148", "148A", "156", "270A", "274"]:
            s, _ = Section.objects.get_or_create(act="IT1961", number=num, effective_from=None,
                                                 defaults={"title": "(demo, title to be entered by CA)"})
            p1961.append(s)
        wf = Workflow.default()
        ptypes = {}
        for code, name, prefix, kind in [("SCRUTINY", "Scrutiny assessment (demo)", "143IT", "AY"),
                                         ("REASSESS", "Reassessment (demo)", "148IT", "AY"),
                                         ("SEARCH", "Search assessment (demo)", "153IT", "BLOCK"),
                                         ("PENALTY", "Penalty (demo)", "270IT", "AY")]:
            ptypes[code], _ = ProceedingType.objects.get_or_create(code=code, defaults=dict(
                name=name, case_prefix=prefix, period_kind=kind, workflow=wf))
        reply, _ = TaskType.objects.get_or_create(name="Reply to notice", defaults={"is_compliance": True})
        gather, _ = TaskType.objects.get_or_create(name="Collect information from client", defaults={"is_compliance": False, "default_buffer_days": 5})
        hearing, _ = TaskType.objects.get_or_create(name="Attend hearing", defaults={"is_compliance": True})
        for pt in ptypes.values():
            TaskTemplate.objects.get_or_create(proceeding_type=pt, task_type=gather, defaults={"title": "Collect information from client", "buffer_days": 7, "order": 1})
            TaskTemplate.objects.get_or_create(proceeding_type=pt, task_type=reply, defaults={"title": "Prepare and file reply", "buffer_days": 3, "order": 2})
        for name, rank, colour in [("High", 1, "danger"), ("Normal", 2, "primary"), ("Low", 3, "secondary")]:
            Priority.objects.get_or_create(name=name, defaults={"rank": rank, "colour": colour})
        for name in ["Notice", "Order", "Reply", "Acknowledgement"]:
            DocumentType.objects.get_or_create(name=name, defaults={"vault_category": name})
        auth = [Authority.objects.get_or_create(name=f"Demo Officer {i}", defaults=dict(
            designation=d, ward_circle=f"Demo Ward {i}", city="Demo City"))[0]
            for i, d in enumerate(["ITO", "ACIT", "DCIT"], start=1)]
        year = timezone.localdate().year
        Holiday.objects.get_or_create(date=dt.date(year, 12, 25), defaults={"name": "Demo holiday"})

        letters = "ABCDEFGHJKLMNPRSTUVWXYZ"
        assessees = []
        for i in range(12):
            status_letter = "P" if i % 3 else "F"
            pan = "".join(rnd.choice(letters) for _ in range(3)) + status_letter + "Z" + f"{1000 + i:04d}" + rnd.choice(letters)
            g = groups[i % 3]
            a, _ = Assessee.objects.get_or_create(pan=pan, defaults=dict(
                name=f"Demo Assessee {i+1}", father_name=f"Demo Father {i+1}" if status_letter == "P" else "",
                status="INDIVIDUAL" if status_letter == "P" else "FIRM", primary_group=g))
            AssesseeEmail.objects.get_or_create(assessee=a, email=f"assessee{i+1}@example.invalid")
            assessees.append(a)

        today = timezone.localdate()
        staff = [users["senior1"], users["senior2"], users["junior1"], users["junior2"]]
        for i, a in enumerate(assessees):
            pt = list(ptypes.values())[i % 4]
            kw = {"block_period": "2018-19 to 2023-24"} if pt.period_kind == "BLOCK" else {"assessment_year": f"{2020 + i % 4}-{(21 + i % 4) % 100:02d}"}
            case = Case(assessee=a, proceeding_type=pt, accountable_partner=a.primary_group.accountable_partner,
                        authority=auth[i % 3], is_restricted=(i == 11), created_by=users["partner1"], **kw)
            case.save()
            if case.is_restricted:
                case.restricted_users.add(users["senior1"])
            ndate = today - dt.timedelta(days=rnd.randint(5, 40))
            notice = Notice.objects.create(
                case=case, act="IT1961", section=p1961[i % len(p1961)], din=f"DEMO/DIN/{2026}/{100000 + i}",
                notice_date=ndate, service_date=ndate, receipt_date=ndate + dt.timedelta(days=1),
                stated_deadline=today + dt.timedelta(days=rnd.randint(-6, 20)),
                demand_amount=Decimal(rnd.randint(0, 5_00_00_000)) if i % 4 == 0 else None,
                authority=auth[i % 3], created_by=users["partner1"])
            for t in create_tasks_from_templates(users["partner1"], notice):
                if i % 5 != 0:  # leave some unassigned
                    t.executor = staff[i % 4]
                    t.senior = users["senior1"] if i % 2 else users["senior2"]
                    t.junior = users["junior1"] if i % 2 else users["junior2"]
                    if t.executor not in (t.senior, t.junior) and t.executor.role == "SENIOR":
                        t.senior = t.executor
                if case.is_restricted:
                    t.executor, t.senior, t.junior = users["senior1"], users["senior1"], None
                t.priority = Priority.objects.get(name="High" if i % 3 == 0 else "Normal")
                t.estimated_hours = Decimal(rnd.randint(2, 16))
                states = ["ALLOCATION", "UNDER_PREPARATION", "CLIENT_INFO_PENDING", "DRAFT_PREPARED", "SENIOR_REVIEW",
                          "PARTNER_REVIEW", "PENDING_DEPARTMENT"]
                t.state = wf.states.get(code=states[(i + t.pk) % len(states)])
                t.save()
        Substitute.objects.get_or_create(principal=users["partner2"], substitute=users["partner3"],
                                         from_date=today, to_date=today + dt.timedelta(days=10))
