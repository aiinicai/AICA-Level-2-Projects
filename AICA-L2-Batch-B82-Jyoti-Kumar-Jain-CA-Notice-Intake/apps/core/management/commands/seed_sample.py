"""Load a SMALL synthetic sample (two assessees, two cases) for the GitHub / capstone demo.

All names, PANs, DINs and e-mail addresses are made up. Never run this against a live office database.

    python manage.py seed_sample                      # sample masters, 2 cases, 2 notices, tasks
    python manage.py seed_sample --incoming "D:\\Demo\\Incoming Notices"   # also set up a watched folder
"""
import datetime as dt
from decimal import Decimal
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.cases.models import Case, Notice, NoticeQuestion
from apps.core.middleware import acting_as
from apps.masters.models import (Assessee, AssesseeEmail, Authority, DocumentType, Group, Priority, ProceedingType,
                                 Section, TaskTemplate, TaskType, Workflow)
from apps.tasks.services import create_tasks_from_templates

SAMPLE_PASSWORD = "Demo-Only-Pass-2026"  # demo login only; change it after the first login

USERS = [
    # username, first name, role, admin, verifier
    ("demo_partner", "Demo Partner", "PARTNER", True, True),
    ("demo_senior", "Demo Senior", "SENIOR", False, True),
]

ASSESSEES = [
    # PAN (fictional), name, father name, status, e-mail
    ("ZZZPZ1111Z", "Ramesh Sample Kumar", "Suresh Sample Kumar", "INDIVIDUAL", "ramesh.sample@example.invalid"),
    ("ZZZFZ2222Z", "Sample Traders (Partnership Firm)", "", "FIRM", "accounts@sampletraders.example.invalid"),
]


class Command(BaseCommand):
    help = "Load two synthetic sample records (demo only). Refuses if cases already exist, unless --force."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true")
        parser.add_argument("--incoming", default="", help="Folder to register as the Incoming Notices folder")

    @transaction.atomic
    def handle(self, force=False, incoming="", **o):
        if Case.objects.exists() and not force:
            raise CommandError("Cases already exist. Sample data is for an empty database only.")
        users = {}
        for username, first, role, admin, verifier in USERS:
            u, created = User.objects.get_or_create(username=username, defaults=dict(
                first_name=first, last_name="(sample)", role=role, is_admin=admin,
                all_groups_visibility=(role == "PARTNER"), is_verifier=verifier))
            if created:
                u.set_password(SAMPLE_PASSWORD)
                u.save()
            users[username] = u
        with acting_as(users["demo_partner"]):
            self._seed(users)
            if incoming:
                self._incoming(Path(incoming))
        self.stdout.write(self.style.SUCCESS(
            f"Sample data loaded: 2 assessees, 2 cases. Log in as demo_partner / {SAMPLE_PASSWORD}"))

    def _seed(self, users):
        partner, senior = users["demo_partner"], users["demo_senior"]
        wf = Workflow.default()
        group, _ = Group.objects.get_or_create(code="SAMPLE", defaults={"name": "Sample Client Group",
                                                                         "accountable_partner": partner})
        sec = {}
        for num, title in [("142(1)", "Inquiry before assessment"), ("148A", "Show cause before reopening"),
                           ("143(2)", "Notice for scrutiny")]:
            sec[num], _ = Section.objects.get_or_create(act="IT1961", number=num, effective_from=None,
                                                        defaults={"title": title})
        ptypes = {}
        for code, name, prefix, hints in [("SC-02", "Other scrutiny assessments", "SC", "142(1), 143(2), 143(3)"),
                                          ("RA-01", "Proceedings under section 148A", "RA", "148A")]:
            ptypes[code], _ = ProceedingType.objects.get_or_create(code=code, defaults=dict(
                name=name, case_prefix=prefix, period_kind="AY", workflow=wf))
            if hasattr(ptypes[code], "section_hints") and not ptypes[code].section_hints:
                ptypes[code].section_hints = hints
                ptypes[code].save()
        gather, _ = TaskType.objects.get_or_create(name="Collect information from client",
                                                   defaults={"is_compliance": False, "default_buffer_days": 5})
        reply, _ = TaskType.objects.get_or_create(name="Reply to notice", defaults={"is_compliance": True})
        for pt in ptypes.values():
            TaskTemplate.objects.get_or_create(proceeding_type=pt, task_type=gather, defaults={
                "title": "Collect information from client", "buffer_days": 7, "order": 1})
            TaskTemplate.objects.get_or_create(proceeding_type=pt, task_type=reply, defaults={
                "title": "Prepare and file reply on the e-filing portal", "buffer_days": 3, "order": 2})
        for name, rank, colour in [("High", 1, "danger"), ("Normal", 2, "primary"), ("Low", 3, "secondary")]:
            Priority.objects.get_or_create(name=name, defaults={"rank": rank, "colour": colour})
        for name in ["Notice", "Order", "Reply", "Acknowledgement"]:
            DocumentType.objects.get_or_create(name=name, defaults={"vault_category": name})
        officer, _ = Authority.objects.get_or_create(name="Sample Assessing Officer", defaults=dict(
            designation="ITO", ward_circle="Ward 1(1), Sample City", city="Sample City"))

        assessees = []
        for pan, name, father, status, email in ASSESSEES:
            a, _ = Assessee.objects.get_or_create(pan=pan, defaults=dict(
                name=name, father_name=father, status=status, primary_group=group))
            AssesseeEmail.objects.get_or_create(assessee=a, email=email)
            assessees.append(a)

        today = timezone.localdate()
        specs = [
            # assessee, proceeding, AY, section, DIN, days ago issued, days to deadline, questions
            (assessees[0], "SC-02", "2024-25", "142(1)", "ITBA/AST/F/142(1)/2026-27/1000000001(1)", 6, 9,
             ["Furnish bank statements of all accounts for FY 2023-24.",
              "Explain the source of cash deposit of Rs. 4,50,000 in savings account."]),
            (assessees[1], "RA-01", "2022-23", "148A", "ITBA/AST/S/148A/2026-27/1000000002(1)", 3, 4,
             ["Show cause why the case should not be reopened for AY 2022-23."]),
        ]
        staff = Priority.objects.get(name="High"), Priority.objects.get(name="Normal")
        for i, (a, code, ay, s, din, ago, due, questions) in enumerate(specs):
            case = Case(assessee=a, group=group, proceeding_type=ptypes[code], assessment_year=ay,
                        accountable_partner=partner, authority=officer, created_by=partner,
                        description="Synthetic sample case for the capstone demo.")
            case.save()
            ndate = today - dt.timedelta(days=ago)
            notice = Notice.objects.create(
                case=case, act="IT1961", section=sec[s], din=din, notice_date=ndate, service_date=ndate,
                receipt_date=ndate, stated_deadline=today + dt.timedelta(days=due), authority=officer,
                demand_amount=Decimal("450000") if i == 0 else None, created_by=partner,
                description="Sample notice (synthetic).")
            for n, text in enumerate(questions, start=1):
                NoticeQuestion.objects.create(notice=notice, number=str(n), text=text, order=n)
            for t in create_tasks_from_templates(partner, notice):
                t.executor = senior
                t.senior = senior
                t.priority = staff[0] if due <= 5 else staff[1]
                t.estimated_hours = Decimal("4")
                t.save()

    def _incoming(self, folder):
        """Register a watched Incoming Notices folder (used by the portable .exe demo)."""
        from apps.core.models import AppFolders
        from apps.intake.models import Source

        folder.mkdir(parents=True, exist_ok=True)
        f = AppFolders.get()
        f.incoming_path = str(folder)
        f.completed_at = timezone.now()
        f.save()
        Source.objects.get_or_create(kind=Source.FOLDER, folder_path=str(folder),
                                     defaults={"name": "Incoming Notices (demo)"})
