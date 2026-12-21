import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
TAN_RE = re.compile(r"^[A-Z]{4}[0-9]{5}[A-Z]$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$")
CIN_RE = re.compile(r"^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$")


def _check(rx, value, label, example):
    if value and not rx.match(value):
        raise ValidationError(f"{label} format looks wrong (for example {example}).")


def validate_tan(value):
    _check(TAN_RE, value, "TAN", "ABCD12345E")


def validate_gstin(value):
    _check(GSTIN_RE, value, "GSTIN", "18ABCDE1234F1Z5")


def validate_cin(value):
    _check(CIN_RE, value, "CIN", "U12345AS2010PTC012345")

# 4th character of PAN -> assessee status
PAN_STATUS = {
    "P": "INDIVIDUAL", "H": "HUF", "F": "FIRM", "C": "COMPANY", "A": "AOP", "B": "BOI",
    "T": "TRUST", "L": "LOCAL_AUTHORITY", "J": "AJP", "G": "GOVERNMENT",
}


def validate_pan(value):
    if not PAN_RE.match(value or ""):
        raise ValidationError("PAN must be 5 letters, 4 digits, 1 letter (for example ABCDE1234F).")


class ActiveModel(models.Model):
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        abstract = True


class Group(ActiveModel):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    accountable_partner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        limit_choices_to={"role": "PARTNER"}, related_name="accountable_groups",
    )

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class Assessee(ActiveModel):
    STATUS_CHOICES = [(v, v.replace("_", " ").title()) for v in dict.fromkeys(PAN_STATUS.values())]

    pan = models.CharField("PAN", max_length=10, unique=True, validators=[validate_pan])
    name = models.CharField(max_length=200)
    father_name = models.CharField("Father's name", max_length=200, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    primary_group = models.ForeignKey(Group, null=True, blank=True, on_delete=models.PROTECT, related_name="primary_assessees")
    groups = models.ManyToManyField(Group, through="AssesseeGroup", related_name="assessees", blank=True)

    # Extra details captured from the office's Computax master (decided 16-12-2026).
    # Business name and other names go into AssesseeAlias; emails into AssesseeEmail.
    RES_CHOICES = [("RESIDENT", "Resident"), ("RNOR", "Resident but not ordinarily resident"),
                   ("NON_RESIDENT", "Non-resident")]
    computax_code = models.CharField("Computax code", max_length=20, blank=True, db_index=True)
    ao_code = models.CharField("AO code", max_length=40, blank=True)
    mobile = models.CharField(max_length=40, blank=True)
    residential_status = models.CharField(max_length=12, choices=RES_CHOICES, blank=True)
    tan = models.CharField("TAN", max_length=10, blank=True, validators=[validate_tan])
    gstin = models.CharField("GSTIN", max_length=15, blank=True, validators=[validate_gstin])
    cin = models.CharField("CIN", max_length=21, blank=True, validators=[validate_cin])
    firm_names = models.TextField("Partnership firm(s)", blank=True,
                                  help_text="Firms this person is a partner in, as recorded in Computax")
    partner_director_names = models.TextField("Partners / directors", blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.pan})"

    def clean(self):
        self.pan = (self.pan or "").upper().strip()
        for f in ("tan", "gstin", "cin"):
            setattr(self, f, (getattr(self, f) or "").upper().strip())
        validate_pan(self.pan)
        expected = PAN_STATUS.get(self.pan[3])
        if self.status and expected and expected != self.status:
            raise ValidationError({"status": f"PAN 4th letter '{self.pan[3]}' means {expected.title()}, not {self.status.title()}."})

    def save(self, *args, **kwargs):
        self.pan = (self.pan or "").upper().strip()
        super().save(*args, **kwargs)
        if self.primary_group_id:
            AssesseeGroup.objects.filter(assessee=self).exclude(group_id=self.primary_group_id).update(is_primary=False)
            link, _ = AssesseeGroup.objects.get_or_create(assessee=self, group_id=self.primary_group_id)
            if not link.is_primary:
                link.is_primary = True
                link.save()


class AssesseeGroup(models.Model):
    assessee = models.ForeignKey(Assessee, on_delete=models.CASCADE)
    group = models.ForeignKey(Group, on_delete=models.PROTECT)
    is_primary = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["assessee", "group"], name="uniq_assessee_group"),
            models.UniqueConstraint(fields=["assessee"], condition=Q(is_primary=True), name="one_primary_group"),
        ]

    def __str__(self):
        return f"{self.assessee} in {self.group}"


class AssesseeAlias(models.Model):
    ALIAS, HISTORICAL, BUSINESS = "ALIAS", "HISTORICAL", "BUSINESS"
    assessee = models.ForeignKey(Assessee, on_delete=models.CASCADE, related_name="aliases")
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=10, choices=[(ALIAS, "Alias"), (HISTORICAL, "Historical name"), (BUSINESS, "Business name")],
                            default=ALIAS)
    valid_to = models.DateField(null=True, blank=True)

    def __str__(self):
        return self.name


class AssesseeEmail(models.Model):
    assessee = models.ForeignKey(Assessee, on_delete=models.CASCADE, related_name="emails")
    email = models.EmailField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["assessee", "email"], name="uniq_assessee_email")]

    def __str__(self):
        return self.email


class Workflow(ActiveModel):
    name = models.CharField(max_length=80, unique=True)
    is_default = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["is_default"], condition=Q(is_default=True), name="one_default_workflow")]

    def __str__(self):
        return self.name

    @classmethod
    def default(cls):
        return cls.objects.get(is_default=True)


class WorkflowState(models.Model):
    COLOURS = [(c, c) for c in ("secondary", "primary", "info", "warning", "danger", "success", "dark")]
    workflow = models.ForeignKey(Workflow, on_delete=models.CASCADE, related_name="states")
    code = models.CharField(max_length=40)
    label = models.CharField(max_length=80)
    order = models.PositiveIntegerField()
    colour = models.CharField(max_length=12, choices=COLOURS, default="secondary")
    is_terminal = models.BooleanField(default=False)
    is_side = models.BooleanField(default=False, help_text="Side state (adjournment, escalation, pending action)")

    class Meta:
        ordering = ["workflow", "order"]
        constraints = [models.UniqueConstraint(fields=["workflow", "code"], name="uniq_state_code")]

    def __str__(self):
        return self.label


class WorkflowTransition(models.Model):
    workflow = models.ForeignKey(Workflow, on_delete=models.CASCADE, related_name="transitions")
    from_state = models.ForeignKey(WorkflowState, on_delete=models.CASCADE, related_name="out_transitions")
    to_state = models.ForeignKey(WorkflowState, on_delete=models.CASCADE, related_name="in_transitions")
    label = models.CharField(max_length=80)
    allowed_roles = models.CharField(max_length=60, default="PARTNER,SENIOR,JUNIOR",
                                     help_text="Comma-separated: PARTNER, SENIOR, JUNIOR")
    required_cap = models.CharField(max_length=40, blank=True, help_text="Extra capability needed, if any")
    needs_reason = models.BooleanField(default=False)

    class Meta:
        ordering = ["workflow", "from_state__order", "to_state__order"]
        constraints = [models.UniqueConstraint(fields=["from_state", "to_state"], name="uniq_transition")]

    def __str__(self):
        return f"{self.from_state} → {self.to_state}"

    def roles(self):
        return {r.strip().upper() for r in self.allowed_roles.split(",") if r.strip()}


class ProceedingType(ActiveModel):
    PERIOD_KINDS = [("AY", "Assessment year"), ("TAX_YEAR", "Tax year"), ("BLOCK", "Block period"),
                    ("SEARCH_DATE", "Search date")]
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    case_prefix = models.CharField(max_length=12, unique=True, help_text="Case ID prefix, for example 148IT")
    period_kind = models.CharField(max_length=12, choices=PERIOD_KINDS, default="AY")
    workflow = models.ForeignKey(Workflow, null=True, blank=True, on_delete=models.PROTECT,
                                 help_text="Blank = default workflow")
    section_hints = models.CharField(max_length=200, blank=True,
                                     help_text="Sections that usually start this proceeding, comma-separated "
                                               "(e.g. 148A, 148). Used to suggest the proceeding for a new notice.")

    def hint_list(self):
        return [h.strip().upper() for h in self.section_hints.split(",") if h.strip()]

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} – {self.name}"


class Section(ActiveModel):
    ACTS = [("IT1961", "Income-tax Act, 1961"), ("IT2025", "Income-tax Act, 2025")]
    act = models.CharField(max_length=6, choices=ACTS)
    number = models.CharField("Section", max_length=30)
    title = models.CharField(max_length=200, blank=True, help_text="Entered by the CA")
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["act", "number"]
        constraints = [models.UniqueConstraint(fields=["act", "number", "effective_from"], name="uniq_section",
                                               nulls_distinct=False)]

    def __str__(self):
        return f"{self.number} ({self.get_act_display()})"


class Authority(ActiveModel):
    name = models.CharField(max_length=150)
    designation = models.CharField(max_length=80, blank=True)
    ward_circle = models.CharField("Ward / Circle", max_length=120, blank=True)
    city = models.CharField(max_length=80, blank=True)
    email = models.EmailField(blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "authorities"

    def __str__(self):
        return " ".join(x for x in [self.designation, self.ward_circle, self.city] if x) or self.name


class TaskType(ActiveModel):
    name = models.CharField(max_length=120, unique=True)
    is_compliance = models.BooleanField(default=True,
                                        help_text="Compliance tasks need acknowledgement or partner closure to close")
    default_buffer_days = models.PositiveSmallIntegerField(default=3, validators=[MinValueValidator(3), MaxValueValidator(7)])

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Priority(ActiveModel):
    name = models.CharField(max_length=40, unique=True)
    rank = models.PositiveSmallIntegerField(default=3, help_text="1 = highest")
    colour = models.CharField(max_length=12, choices=WorkflowState.COLOURS, default="secondary")

    class Meta:
        ordering = ["rank"]
        verbose_name_plural = "priorities"

    def __str__(self):
        return self.name


class DocumentType(ActiveModel):
    name = models.CharField(max_length=120, unique=True)
    vault_category = models.CharField(max_length=60, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Holiday(models.Model):
    date = models.DateField(unique=True)
    name = models.CharField(max_length=120)

    class Meta:
        ordering = ["date"]

    def __str__(self):
        return f"{self.date:%d-%m-%Y} {self.name}"


class TaskTemplate(ActiveModel):
    """Suggested tasks per proceeding type (answer 11: partners add tasks; buffer 3 to 7 days)."""

    proceeding_type = models.ForeignKey(ProceedingType, on_delete=models.CASCADE, related_name="task_templates")
    task_type = models.ForeignKey(TaskType, on_delete=models.PROTECT)
    title = models.CharField(max_length=200)
    buffer_days = models.PositiveSmallIntegerField(default=3, validators=[MinValueValidator(3), MaxValueValidator(7)],
                                                   help_text="Internal deadline = deadline minus these days")
    order = models.PositiveSmallIntegerField(default=1)
    applies_to_sections = models.CharField(
        "Applies to sections", max_length=200, blank=True,
        help_text="Comma-separated, e.g. 142(1), 143(2). Blank = every notice in this proceeding.")

    def section_list(self):
        return [x.strip().upper().replace(" ", "") for x in self.applies_to_sections.split(",") if x.strip()]

    def applies_to(self, section_number):
        hints = self.section_list()
        if not hints:
            return True
        if not section_number:
            return False
        s = section_number.upper().replace(" ", "")
        base = s.split("(")[0]
        return s in hints or base in hints

    class Meta:
        ordering = ["proceeding_type", "order"]

    def __str__(self):
        return f"{self.proceeding_type.code}: {self.title}"


class BulkUpload(models.Model):
    PREVIEW, COMMITTED, CANCELLED = "PREVIEW", "COMMITTED", "CANCELLED"
    master = models.CharField(max_length=40)
    file_name = models.CharField(max_length=200)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    at = models.DateTimeField(default=timezone.now)
    rows = models.JSONField(default=list)
    status = models.CharField(max_length=10, default=PREVIEW)
    summary = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return f"{self.master} upload {self.file_name}"
