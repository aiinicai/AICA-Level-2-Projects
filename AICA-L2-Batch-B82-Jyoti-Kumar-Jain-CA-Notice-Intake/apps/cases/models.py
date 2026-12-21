import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from apps.masters.models import Assessee, Authority, Group, ProceedingType, Section

AY_RE = re.compile(r"^(\d{4})-(\d{2})$")


def validate_ay(value):
    m = AY_RE.match(value or "")
    if not m or (int(m.group(1)) + 1) % 100 != int(m.group(2)):
        raise ValidationError("Use the form 2023-24.")


class CaseSequence(models.Model):
    prefix = models.CharField(max_length=12, primary_key=True)
    last_number = models.PositiveIntegerField(default=100)

    @classmethod
    def next_code(cls, prefix):
        """Running number per prefix starting at 101, e.g. '148IT 101' (decided 15-12-2026)."""
        with transaction.atomic():
            seq, _ = cls.objects.select_for_update().get_or_create(prefix=prefix)
            seq.last_number = max(seq.last_number, 100) + 1
            seq.save()
            return f"{prefix} {seq.last_number}"


class Case(models.Model):
    OPEN, CLOSED = "OPEN", "CLOSED"
    case_code = models.CharField("Case ID", max_length=30, unique=True, editable=False)
    assessee = models.ForeignKey(Assessee, on_delete=models.PROTECT, related_name="cases")
    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="cases", null=True, blank=True)
    proceeding_type = models.ForeignKey(ProceedingType, on_delete=models.PROTECT)
    assessment_year = models.CharField("AY", max_length=7, blank=True, validators=[validate_ay])
    tax_year = models.CharField(max_length=7, blank=True, validators=[validate_ay])
    block_period = models.CharField(max_length=40, blank=True, help_text="For example 2016-17 to 2022-23")
    search_date = models.DateField(null=True, blank=True)
    authority = models.ForeignKey(Authority, null=True, blank=True, on_delete=models.PROTECT)
    accountable_partner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                            limit_choices_to={"role": "PARTNER"}, related_name="accountable_cases")
    is_restricted = models.BooleanField("Restricted case", default=False)
    restricted_users = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="restricted_cases")
    status = models.CharField(max_length=10, choices=[(OPEN, "Open"), (CLOSED, "Closed")], default=OPEN)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT,
                                   related_name="+", editable=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.case_code} {self.assessee.name}"

    @property
    def period(self):
        return self.assessment_year or self.tax_year or self.block_period or (
            self.search_date.strftime("%d-%m-%Y") if self.search_date else "")

    def clean(self):
        kind = self.proceeding_type.period_kind if self.proceeding_type_id else None
        need = {"AY": "assessment_year", "TAX_YEAR": "tax_year", "BLOCK": "block_period", "SEARCH_DATE": "search_date"}.get(kind)
        if need and not getattr(self, need):
            raise ValidationError({need: "Required for this proceeding type."})

    def save(self, *args, **kwargs):
        if not self.group_id and self.assessee_id:
            self.group_id = self.assessee.primary_group_id
        if not self.case_code:
            self.case_code = CaseSequence.next_code(self.proceeding_type.case_prefix)
        super().save(*args, **kwargs)


class Notice(models.Model):
    MANUAL, FOLDER, MAIL = "MANUAL", "FOLDER", "MAIL"
    case = models.ForeignKey(Case, on_delete=models.PROTECT, related_name="notices")
    act = models.CharField(max_length=6, choices=Section.ACTS, default="IT1961")
    section = models.ForeignKey(Section, null=True, blank=True, on_delete=models.PROTECT)
    din = models.CharField("DIN", max_length=80, blank=True, db_index=True)
    notice_date = models.DateField(null=True, blank=True)
    service_date = models.DateField(null=True, blank=True)
    receipt_date = models.DateField(null=True, blank=True)
    stated_deadline = models.DateField("Response deadline stated in notice", null=True, blank=True)
    hearing_at = models.DateTimeField(null=True, blank=True)
    authority = models.ForeignKey(Authority, null=True, blank=True, on_delete=models.PROTECT)
    demand_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    penalty_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    source = models.CharField(max_length=10, default=MANUAL,
                              choices=[(MANUAL, "Manual"), (FOLDER, "Folder"), (MAIL, "Mail")], editable=False)
    description = models.TextField(blank=True)
    document = models.ForeignKey("vault.DocumentVersion", null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="notices", editable=False)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT,
                                   related_name="+", editable=False)

    class Meta:
        ordering = ["-notice_date", "-id"]

    def __str__(self):
        sec = self.section.number if self.section_id else "notice"
        d = self.notice_date.strftime("%d-%m-%Y") if self.notice_date else "undated"
        return f"u/s {sec} dated {d}"

    def clean(self):
        if self.section_id and self.section.act != self.act:
            raise ValidationError({"section": "Section belongs to a different Act."})
        for a, b, msg in [("notice_date", "service_date", "Service date is before the notice date."),
                          ("notice_date", "receipt_date", "Receipt date is before the notice date.")]:
            if getattr(self, a) and getattr(self, b) and getattr(self, b) < getattr(self, a):
                raise ValidationError({b: msg})


class NoticeLink(models.Model):
    """A revised notice, corrigendum or adjournment is a NEW notice linked to the earlier one."""

    RELATIONS = [("REVISES", "Revises"), ("CORRECTS", "Corrigendum to"), ("ADJOURNS", "Adjourns"),
                 ("FOLLOWS_UP", "Follows up")]
    from_notice = models.ForeignKey(Notice, on_delete=models.CASCADE, related_name="links_out")
    to_notice = models.ForeignKey(Notice, on_delete=models.PROTECT, related_name="links_in")
    relation = models.CharField(max_length=12, choices=RELATIONS)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["from_notice", "to_notice"], name="uniq_notice_link"),
            models.CheckConstraint(condition=~models.Q(from_notice=models.F("to_notice")), name="notice_link_not_self"),
        ]

    def __str__(self):
        return f"{self.from_notice} {self.get_relation_display()} {self.to_notice}"


class NoticeQuestion(models.Model):
    """One numbered item of a notice's questionnaire, tracked until it is answered.
    The text is copied verbatim from the notice as approved by the verifier."""
    OPEN, IN_PROGRESS, ANSWERED, NOT_APPLICABLE = "OPEN", "IN_PROGRESS", "ANSWERED", "NA"
    STATUSES = [(OPEN, "Open"), (IN_PROGRESS, "In progress"), (ANSWERED, "Answered"), (NOT_APPLICABLE, "Not applicable")]
    notice = models.ForeignKey(Notice, on_delete=models.CASCADE, related_name="questions")
    number = models.CharField(max_length=12)
    text = models.TextField()
    status = models.CharField(max_length=12, choices=STATUSES, default=OPEN)
    task = models.ForeignKey("tasks.Task", null=True, blank=True, on_delete=models.SET_NULL, related_name="questions")
    response_note = models.TextField(blank=True)
    page = models.PositiveSmallIntegerField(null=True, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    updated_at = models.DateTimeField(default=timezone.now)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="+")

    class Meta:
        ordering = ["notice", "order", "id"]

    def __str__(self):
        return f"Q{self.number}"
